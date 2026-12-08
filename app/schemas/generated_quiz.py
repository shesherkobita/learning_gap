from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


OptionId = Literal["A", "B", "C", "D"]
Difficulty = Literal["Easy", "Medium", "Hard"]


class GeneratedOption(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    id: OptionId
    text: str = Field(min_length=1, max_length=1000)


class GeneratedQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    question: str = Field(min_length=1, max_length=3000)
    options: list[GeneratedOption] = Field(min_length=4, max_length=4)
    correct_answer: OptionId
    explanation: str = Field(min_length=1, max_length=3000)

    @field_validator("options")
    @classmethod
    def validate_options(cls, options: list[GeneratedOption]) -> list[GeneratedOption]:
        if [option.id for option in options] != ["A", "B", "C", "D"]:
            raise ValueError("Options must be ordered A, B, C, D")
        normalized = [" ".join(option.text.casefold().split()) for option in options]
        if len(set(normalized)) != 4:
            raise ValueError("Option text must be unique")
        return options


class GeneratedQuiz(BaseModel):
    model_config = ConfigDict(extra="forbid")

    questions: list[GeneratedQuestion] = Field(min_length=1, max_length=15)


class GenerateQuizRequest(BaseModel):
    topic_id: int = Field(ge=1)
    difficulty: Difficulty
    question_count: Literal[5, 10, 15]


class GeneratedQuizAnswer(BaseModel):
    question_id: int = Field(ge=1)
    option_id: OptionId


class GeneratedQuizSubmission(BaseModel):
    answers: list[GeneratedQuizAnswer] = Field(min_length=5, max_length=15)

