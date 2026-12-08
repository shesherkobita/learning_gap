import json
import sys
import types
import unittest
from unittest.mock import patch

from pydantic import ValidationError
from fastapi import HTTPException

from app.core.config import settings
from app.schemas.generated_quiz import GeneratedQuiz
from app.services import gemini_quiz
from app.services.gemini_quiz import QuizGenerationError, TopicPrompt
from app.routers import learning


def payload(count=5):
    return {"questions": [{
        "question": f"What is {i} + 1?",
        "options": [
            {"id": "A", "text": str(i + 1)},
            {"id": "B", "text": str(i + 2)},
            {"id": "C", "text": str(i + 3)},
            {"id": "D", "text": str(i + 4)},
        ],
        "correct_answer": "A",
        "explanation": "Add one to the number.",
    } for i in range(count)]}


class GeneratedQuizValidationTests(unittest.TestCase):
    def test_accepts_exact_four_unique_options(self):
        self.assertEqual(len(GeneratedQuiz.model_validate(payload()).questions), 5)

    def test_rejects_missing_options_and_duplicate_text(self):
        invalid = payload()
        invalid["questions"][0]["options"] = invalid["questions"][0]["options"][:3]
        with self.assertRaises(ValidationError):
            GeneratedQuiz.model_validate(invalid)
        invalid = payload()
        invalid["questions"][0]["options"][1]["text"] = invalid["questions"][0]["options"][0]["text"]
        with self.assertRaises(ValidationError):
            GeneratedQuiz.model_validate(invalid)

    def test_rejects_empty_text_bad_answer_and_missing_explanation(self):
        for field, value in (("question", " "), ("correct_answer", "E"), ("explanation", "")):
            invalid = payload()
            invalid["questions"][0][field] = value
            with self.subTest(field=field), self.assertRaises(ValidationError):
                GeneratedQuiz.model_validate(invalid)


class GeminiServiceTests(unittest.TestCase):
    def test_successful_generation_and_one_controlled_retry(self):
        with patch.object(gemini_quiz, "_call_gemini", side_effect=["not json", json.dumps(payload())]) as call:
            result = gemini_quiz.generate_quiz(TopicPrompt("Fractions"), "Easy", 5)
        self.assertEqual(len(result.questions), 5)
        self.assertEqual(call.call_count, 2)
        self.assertIn("Regenerate the entire quiz", call.call_args_list[1].args[0])

    def test_rejects_wrong_question_count_after_retry(self):
        with patch.object(gemini_quiz, "_call_gemini", return_value=json.dumps(payload(4))):
            with self.assertRaises(QuizGenerationError):
                gemini_quiz.generate_quiz(TopicPrompt("Fractions"), "Easy", 5)

    def _install_sdk_stub(self):
        google = types.ModuleType("google")
        google.__path__ = []
        genai = types.ModuleType("google.genai")
        genai.types = types.SimpleNamespace(
            HttpOptions=lambda **kwargs: kwargs,
            GenerateContentConfig=lambda **kwargs: kwargs,
            Schema=lambda **kwargs: kwargs,
            Type=types.SimpleNamespace(OBJECT="OBJECT", ARRAY="ARRAY", STRING="STRING"),
        )
        google.genai = genai
        return patch.dict(sys.modules, {"google": google, "google.genai": genai})

    def test_missing_key_fails_without_provider_call(self):
        with patch.object(settings, "gemini_api_key", None), patch.object(gemini_quiz, "create_client") as client:
            with self.assertRaises(QuizGenerationError) as error:
                gemini_quiz._call_gemini("prompt")
        self.assertEqual(error.exception.status_code, 503)
        client.assert_not_called()

    def test_authentication_timeout_and_rate_limit_errors_are_safe(self):
        cases = ((401, 503), (403, 503), (429, 503))
        for provider_code, expected_status in cases:
            error = RuntimeError("secret provider diagnostic")
            error.code = provider_code
            fake_client = types.SimpleNamespace(models=types.SimpleNamespace(generate_content=lambda **kwargs: (_ for _ in ()).throw(error)), close=lambda: None)
            with self.subTest(code=provider_code), self._install_sdk_stub(), \
                    patch.object(settings, "gemini_api_key", "test-key"), \
                    patch.object(gemini_quiz, "create_client", return_value=fake_client):
                with self.assertRaises(QuizGenerationError) as result:
                    gemini_quiz._call_gemini("prompt")
            self.assertEqual(result.exception.status_code, expected_status)
            self.assertNotIn("secret provider diagnostic", str(result.exception))

        error = TimeoutError("network timeout")
        fake_client = types.SimpleNamespace(models=types.SimpleNamespace(generate_content=lambda **kwargs: (_ for _ in ()).throw(error)), close=lambda: None)
        with self._install_sdk_stub(), patch.object(settings, "gemini_api_key", "test-key"), patch.object(gemini_quiz, "create_client", return_value=fake_client):
            with self.assertRaises(QuizGenerationError) as result:
                gemini_quiz._call_gemini("prompt")
        self.assertEqual(result.exception.status_code, 504)


class FakeResult:
    def __init__(self, rows=None, scalar=None):
        self.rows = rows or []
        self.scalar = scalar

    def mappings(self):
        return self

    def all(self):
        return self.rows

    def first(self):
        return self.rows[0] if self.rows else None

    def one(self):
        return self.rows[0]

    def scalar_one(self):
        return self.scalar


class FakeQuizDatabase:
    def __init__(self, fail_on_option=False):
        self.statements = []
        self.question_id = 100
        self.fail_on_option = fail_on_option
        self.committed = False
        self.rolled_back = False

    def execute(self, statement, params=None):
        sql = str(statement)
        self.statements.append((sql, params or {}))
        if "SELECT topic_name,description FROM topic" in sql:
            return FakeResult([{"topic_name": "Fractions", "description": "Number concepts"}])
        if "INSERT INTO assessment" in sql:
            return FakeResult([{"assessment_id": 44, "generated_at": "2026-12-07T00:00:00Z"}])
        if "INSERT INTO question(" in sql:
            self.question_id += 1
            return FakeResult(scalar=self.question_id)
        if self.fail_on_option and "INSERT INTO question_option" in sql:
            raise RuntimeError("simulated database failure")
        return FakeResult()

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True


class GeneratedQuizApiTests(unittest.TestCase):
    def test_persists_all_questions_and_options_before_returning_quiz(self):
        db = FakeQuizDatabase()
        quiz = GeneratedQuiz.model_validate(payload())
        request_data = {"topic_id": 1, "difficulty": "Easy", "question_count": 5}
        with patch.object(learning, "current", return_value={"student_id": 7}), \
                patch.object(learning, "generate_quiz", return_value=quiz):
            response = learning.generate_student_quiz(learning.GenerateQuizRequest(**request_data), None, db)
        self.assertTrue(db.committed)
        self.assertFalse(db.rolled_back)
        self.assertEqual(sum("INSERT INTO question(" in sql for sql, _ in db.statements), 5)
        self.assertEqual(sum("INSERT INTO question_option" in sql for sql, _ in db.statements), 20)
        self.assertEqual(response["quiz_id"], 44)
        self.assertNotIn("correct_answer", response)
        self.assertNotIn("explanation", response)

    def test_persistence_failure_rolls_back_the_whole_quiz(self):
        db = FakeQuizDatabase(fail_on_option=True)
        with patch.object(learning, "current", return_value={"student_id": 7}), \
                patch.object(learning, "generate_quiz", return_value=GeneratedQuiz.model_validate(payload())):
            with self.assertRaises(RuntimeError):
                learning.generate_student_quiz(learning.GenerateQuizRequest(topic_id=1, difficulty="Easy", question_count=5), None, db)
        self.assertFalse(db.committed)
        self.assertTrue(db.rolled_back)

    def test_attempt_retrieval_never_returns_answer_keys_or_explanations(self):
        class RetrievalDb:
            def execute(self, statement, params=None):
                sql = str(statement)
                if "WHERE a.assessment_id=:quiz AND a.student_id=:sid" in sql:
                    return FakeResult([{"assessment_id": 44, "title": "Fractions practice", "topic_id": 1, "topic_name": "Fractions", "difficulty": "Easy", "generated_at": None, "question_count": 1}])
                if "SELECT q.question_id,q.question_text FROM question" in sql:
                    return FakeResult([{"question_id": 101, "question_text": "Which answer is correct?"}])
                if "FROM question_option" in sql:
                    return FakeResult([{"question_id": 101, "option_text": f"Choice {letter}", "sort_order": index} for index, letter in enumerate("ABCD", 1)])
                raise AssertionError("Unexpected database query")

        with patch.object(learning, "current", return_value={"student_id": 7}):
            result = learning.get_generated_quiz(44, None, RetrievalDb())
        serialized = json.dumps(result)
        self.assertIn("Choice D", serialized)
        self.assertNotIn("correct_answer", serialized)
        self.assertNotIn("explanation", serialized)

    def test_submission_is_graded_and_persisted_by_the_server(self):
        class SubmissionDb:
            def __init__(self):
                self.inserted_answers = 0
                self.committed = False

            def execute(self, statement, params=None):
                sql = str(statement)
                if "INSERT INTO quiz_attempt" in sql:
                    return FakeResult(scalar=900)
                if "WHERE a.assessment_id=:quiz AND a.student_id=:sid" in sql:
                    return FakeResult([{"assessment_id": 44, "question_count": 5}])
                if "correct.sort_order AS correct_order" in sql:
                    return FakeResult([{"question_id": i, "question_text": f"Question {i}", "correct_answer": "correct", "explanation": "Reason", "topic_name": "Fractions", "correct_order": 1} for i in range(101, 106)])
                if "SELECT question_id,option_text,sort_order FROM question_option" in sql:
                    return FakeResult([{"question_id": qid, "option_text": f"Choice {letter}", "sort_order": order} for qid in range(101, 106) for order, letter in enumerate("ABCD", 1)])
                if "INSERT INTO quiz_answer" in sql:
                    self.inserted_answers += 1
                    return FakeResult()
                raise AssertionError("Unexpected database query")

            def commit(self):
                self.committed = True

            def rollback(self):
                self.committed = False

        db = SubmissionDb()
        submission = learning.GeneratedQuizSubmission(answers=[{"question_id": i, "option_id": "A"} for i in range(101, 106)])
        with patch.object(learning, "current", return_value={"student_id": 7}):
            response = learning.submit_generated_quiz(44, submission, None, db)
        self.assertTrue(db.committed)
        self.assertEqual(db.inserted_answers, 5)
        self.assertEqual(response["score"], 100)
        self.assertEqual(response["attempt_id"], 900)

    def test_student_cannot_retrieve_another_students_quiz(self):
        db = FakeResultDatabaseForMissingQuiz()
        with patch.object(learning, "current", return_value={"student_id": 99}):
            with self.assertRaises(HTTPException) as error:
                learning.get_generated_quiz(44, None, db)
        self.assertEqual(error.exception.status_code, 404)

    def test_unauthenticated_student_is_rejected(self):
        db = FakeResultDatabaseForMissingQuiz()
        with patch.object(learning, "current", side_effect=HTTPException(401, "Sign in to continue")):
            with self.assertRaises(HTTPException) as error:
                learning.get_generated_quiz(44, None, db)
        self.assertEqual(error.exception.status_code, 401)

    def test_result_route_reveals_key_and_explanation_only_for_an_owned_attempt(self):
        class ResultDb:
            def execute(self, statement, params=None):
                if "FROM quiz_attempt a JOIN assessment g" in str(statement):
                    return FakeResult([{"attempt_id": 900, "quiz_id": 44, "score": 100, "correct_count": 5, "question_count": 5, "created_at": "2026-12-07", "title": "Fractions", "difficulty": "Easy", "topic_name": "Fractions"}])
                if "FROM quiz_answer qa JOIN question q" in str(statement):
                    return FakeResult([{"question_id": 101, "question_text": "One plus one?", "explanation": "Add one.", "selected_id": "A", "is_correct": True, "selected_text": "2", "correct_text": "2", "correct_order": 1}])
                raise AssertionError("Unexpected database query")

        with patch.object(learning, "current", return_value={"student_id": 7}):
            result = learning.generated_quiz_result(900, None, ResultDb())
        self.assertEqual(result["answers"][0]["correct_option"]["id"], "A")
        self.assertEqual(result["answers"][0]["explanation"], "Add one.")


class FakeResultDatabaseForMissingQuiz:
    def execute(self, statement, params=None):
        return FakeResult()


if __name__ == "__main__":
    unittest.main()
