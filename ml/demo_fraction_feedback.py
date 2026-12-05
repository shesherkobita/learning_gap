"""Show feedback for one answer in the pilot Bangla question bank."""

import argparse
import json
import re
from fractions import Fraction
from pathlib import Path


def main():
    bank_path = Path(__file__).with_name("fractions_question_bank.json")
    bank = json.loads(bank_path.read_text(encoding="utf-8"))
    question_ids = range(1, len(bank) + 1)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("choice", help="Answer choice ID")
    parser.add_argument("--question", type=int, choices=question_ids, default=1, help="Question number")
    parser.add_argument("--follow-up", metavar="FRACTION", help="Answer to the follow-up question")
    args = parser.parse_args()

    question = bank[args.question - 1]
    choices = {choice["id"]: choice for choice in question["choices"]}
    if args.choice not in choices:
        parser.error(f"Choose one of: {', '.join(choices)}.")
    selected = choices[args.choice]
    misconception = selected.get("possible_misconception")
    follow_up = None
    if args.follow_up is not None:
        if misconception is None:
            parser.error("This choice does not have a follow-up question.")
        answer = args.follow_up.strip()
        if not re.fullmatch(r"\d+\s*/\s*\d+", answer):
            parser.error("Enter the follow-up answer as a fraction, such as 1/2.")
        numerator, denominator = map(int, answer.split("/"))
        if denominator == 0:
            parser.error("The denominator must be greater than zero.")
        follow_up = Fraction(numerator, denominator)

    print(question["question"])
    for choice_id, choice in choices.items():
        print(f"{choice_id}) {choice['text']}")
    print(f"\nতোমার উত্তর: {selected['text']}")

    correct_id = question["correct_choice_id"]
    if args.choice == correct_id:
        print("সঠিক উত্তর!")
        return

    print(f"সঠিক উত্তর: {choices[correct_id]['text']}")
    if misconception is None:
        print(question.get("retry_hint", "ভগ্নাংশ দুটির হর সমান করে আবার চেষ্টা করো।"))
        return

    print(f"সম্ভাব্য ভুল: {misconception['description']}")
    print(misconception["explanation"])
    reassessment = misconception["reassessment"]
    print(f"আবার যাচাই: {reassessment['question']}")
    if follow_up is not None:
        if follow_up == Fraction(reassessment["expected_answer"]):
            print("আবার যাচাইয়ের উত্তর সঠিক!")
        else:
            print(question.get("follow_up_retry_hint", "হর দুটি সমান করে আবার চেষ্টা করো।"))


if __name__ == "__main__":
    main()
