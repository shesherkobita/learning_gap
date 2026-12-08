"""Gemini-backed MCQ generation, isolated from route and persistence logic."""

from __future__ import annotations

from dataclasses import dataclass

from pydantic import ValidationError

from app.core.config import settings
from app.schemas.generated_quiz import GeneratedQuiz


class QuizGenerationError(Exception):
    def __init__(self, message: str, *, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True)
class TopicPrompt:
    name: str
    description: str | None = None


def _response_schema(types):
    """Build Google's supported schema without Pydantic's extraProperties flag."""
    schema_type = types.Type
    option = types.Schema(
        type=schema_type.OBJECT,
        required=["id", "text"],
        properties={
            "id": types.Schema(type=schema_type.STRING, enum=["A", "B", "C", "D"]),
            "text": types.Schema(type=schema_type.STRING),
        },
    )
    question = types.Schema(
        type=schema_type.OBJECT,
        required=["question", "options", "correct_answer", "explanation"],
        properties={
            "question": types.Schema(type=schema_type.STRING),
            "options": types.Schema(type=schema_type.ARRAY, items=option),
            "correct_answer": types.Schema(type=schema_type.STRING, enum=["A", "B", "C", "D"]),
            "explanation": types.Schema(type=schema_type.STRING),
        },
    )
    return types.Schema(
        type=schema_type.OBJECT,
        required=["questions"],
        properties={"questions": types.Schema(type=schema_type.ARRAY, items=question)},
    )


def create_client():
    """Import the provider SDK only when a generation request is made."""
    from google import genai
    from google.genai import types

    return genai.Client(
        api_key=settings.gemini_api_key,
        http_options=types.HttpOptions(timeout=60_000),
    )


def _prompt(topic: TopicPrompt, difficulty: str, question_count: int, correction: bool = False) -> str:
    detail = f" Topic description: {topic.description}" if topic.description else ""
    repair = " Your previous response failed backend validation. Regenerate the entire quiz and satisfy every schema and count requirement." if correction else ""
    return (
        f"Create exactly {question_count} original multiple-choice practice questions for the topic "
        f"{topic.name!r}.{detail} Difficulty: {difficulty}. Return an educationally accurate quiz. "
        "Every item must have exactly four distinct options identified A, B, C, and D, one correct "
        "option id, and a clear explanation. Do not include trick questions or ambiguous answers. "
        "Return only data matching the supplied JSON schema; do not add markdown or extra fields."
        f"{repair}"
    )


def _call_gemini(prompt: str) -> str:
    if not settings.gemini_api_key:
        raise QuizGenerationError("Gemini is not configured. Add GEMINI_API_KEY to the backend environment.", status_code=503)
    try:
        from google.genai import types

        client = create_client()
        try:
            response = client.models.generate_content(
                model=settings.gemini_model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=_response_schema(types),
                    temperature=0.4,
                ),
            )
        finally:
            client.close()
        return response.text if response and response.text else ""
    except QuizGenerationError:
        raise
    except TimeoutError as exc:
        raise QuizGenerationError("Gemini took too long to respond. Please try again.", status_code=504) from exc
    except Exception as exc:
        # Provider messages can contain request details. Do not relay or log them.
        status = getattr(exc, "code", None) or getattr(exc, "status_code", None)
        if status == 429:
            raise QuizGenerationError("Gemini is rate limited right now. Please try again shortly.", status_code=503) from exc
        if status in (401, 403):
            raise QuizGenerationError("Gemini credentials were rejected. Check GEMINI_API_KEY.", status_code=503) from exc
        if "timeout" in exc.__class__.__name__.casefold() or "timeout" in str(getattr(exc, "status", "")).casefold():
            raise QuizGenerationError("Gemini took too long to respond. Please try again.", status_code=504) from exc
        raise QuizGenerationError("Gemini could not generate a quiz right now.", status_code=502) from exc


def generate_quiz(topic: TopicPrompt, difficulty: str, question_count: int) -> GeneratedQuiz:
    """Generate, parse, strictly validate, and retry invalid output once."""
    for attempt in range(2):
        raw = _call_gemini(_prompt(topic, difficulty, question_count, correction=attempt == 1))
        try:
            quiz = GeneratedQuiz.model_validate_json(raw)
            if len(quiz.questions) != question_count:
                raise ValueError("Generated question count did not match the request")
            return quiz
        except (ValidationError, ValueError):
            if attempt == 1:
                break
    raise QuizGenerationError("Gemini returned an invalid quiz after one retry. Please generate it again.", status_code=502)
