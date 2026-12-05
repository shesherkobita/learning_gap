"""Check the Bangla fraction question bank and its terminal feedback."""

import json
import subprocess
import sys
import unittest
from fractions import Fraction
from pathlib import Path


FOLDER = Path(__file__).resolve().parent


class QuestionBankChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bank_path = FOLDER / "fractions_question_bank.json"
        cls.bank = json.loads(bank_path.read_text(encoding="utf-8"))

    def run_script(self, script, *args):
        result = subprocess.run(
            [sys.executable, "-X", "utf8", str(FOLDER / script), *args],
            capture_output=True,
            encoding="utf-8",
            timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def run_demo(self, question_number, choice_id, *args):
        return self.run_script(
            "demo_fraction_feedback.py", choice_id, "--question", str(question_number), *args
        )

    def test_question_and_choice_ids(self):
        self.assertTrue(self.bank, "The question bank is empty")
        question_ids = [question["id"] for question in self.bank]
        self.assertEqual(len(question_ids), len(set(question_ids)), "Duplicate question IDs")

        for question in self.bank:
            with self.subTest(question=question["id"]):
                choices = question["choices"]
                choice_ids = [choice["id"] for choice in choices]
                correct_id = question["correct_choice_id"]
                self.assertGreaterEqual(len(choices), 2)
                self.assertEqual(len(choice_ids), len(set(choice_ids)), "Duplicate choice IDs")
                self.assertEqual(choice_ids.count(correct_id), 1, "Expected one correct choice")
                correct_choice = choices[choice_ids.index(correct_id)]
                self.assertNotIn("possible_misconception", correct_choice)
                self.assertTrue(any(choice.get("possible_misconception") for choice in choices))

    def test_feedback_for_every_choice(self):
        for number, question in enumerate(self.bank, start=1):
            for choice in question["choices"]:
                with self.subTest(question=question["id"], choice=choice["id"]):
                    output = self.run_demo(number, choice["id"])
                    self.assertIn(f"তোমার উত্তর: {choice['text']}", output)
                    self.assertEqual(
                        "সঠিক উত্তর!" in output,
                        choice["id"] == question["correct_choice_id"],
                    )
                    misconception = choice.get("possible_misconception")
                    if misconception:
                        self.assertIn(f"সম্ভাব্য ভুল: {misconception['description']}", output)
                        self.assertIn(misconception["explanation"], output)
                        self.assertIn(misconception["reassessment"]["question"], output)
                    else:
                        self.assertNotIn("সম্ভাব্য ভুল:", output)
                        self.assertNotIn("আবার যাচাই:", output)

    def test_follow_up_answers(self):
        for number, question in enumerate(self.bank, start=1):
            for choice in question["choices"]:
                misconception = choice.get("possible_misconception")
                if not misconception:
                    continue
                with self.subTest(question=question["id"], choice=choice["id"]):
                    expected = misconception["reassessment"]["expected_answer"]
                    fraction = Fraction(expected)
                    equivalent = f"{2 * fraction.numerator}/{2 * fraction.denominator}"
                    wrong = f"{fraction.numerator + fraction.denominator}/{fraction.denominator}"
                    for answer in (expected, equivalent):
                        output = self.run_demo(number, choice["id"], "--follow-up", answer)
                        self.assertIn("আবার যাচাইয়ের উত্তর সঠিক!", output)
                    output = self.run_demo(number, choice["id"], "--follow-up", wrong)
                    self.assertNotIn("আবার যাচাইয়ের উত্তর সঠিক!", output)
                    self.assertIn("আবার চেষ্টা করো", output)

    def test_summary_recommends_follow_up_for_repeated_pattern(self):
        question_numbers = {question["id"]: number for number, question in enumerate(self.bank, 1)}
        first = question_numbers["fractions-compare-unit-fractions-01"]
        second = question_numbers["fractions-compare-unit-fractions-02"]
        script = "summarize_fraction_quiz.py"

        repeated = self.run_script(script, f"{second}:b", f"{first}:a")
        self.assertIn("2টি উত্তরে একই ধরনের ভুল", repeated)
        self.assertEqual(repeated.count("ব্যাখ্যা:"), 1)
        self.assertEqual(repeated.count("আবার যাচাই:"), 1)
        self.assertIn("১/৮ ও ১/১০-এর মধ্যে কোনটি বড়? কেন?", repeated)

        single = self.run_script(script, f"{first}:a", f"{second}:a")
        self.assertIn("একটি উত্তরে সম্ভাব্য ভুল", single)
        self.assertNotIn("ব্যাখ্যা:", single)
        self.assertNotIn("আবার যাচাই:", single)


if __name__ == "__main__":
    unittest.main(verbosity=2)
