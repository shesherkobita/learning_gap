"""Summarize possible misconceptions across answered fraction questions."""

import argparse
import json
from collections import Counter
from pathlib import Path


SKILL_NAMES_BN = {
    "Add fractions with unlike denominators": "ভিন্ন হরের ভগ্নাংশ যোগ",
    "Subtract fractions with unlike denominators": "ভিন্ন হরের ভগ্নাংশ বিয়োগ",
    "Compare unit fractions": "একক ভগ্নাংশ তুলনা",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("answers", nargs="+", metavar="QUESTION:CHOICE", help="Example: 3:a 5:b")
    args = parser.parse_args()

    bank_path = Path(__file__).with_name("fractions_question_bank.json")
    bank = json.loads(bank_path.read_text(encoding="utf-8"))
    answered = set()
    evidence = {}
    skill_attempts = Counter()
    skill_correct = Counter()
    for answer in args.answers:
        number_text, separator, choice_id = answer.partition(":")
        try:
            number = int(number_text)
        except ValueError:
            parser.error(f"Invalid answer {answer!r}. Use QUESTION:CHOICE, such as 3:a.")
        if not separator or not 1 <= number <= len(bank):
            parser.error(f"Invalid answer {answer!r}. Use a question number from 1 to {len(bank)}.")
        if number in answered:
            parser.error(f"Question {number} can only be answered once.")

        question = bank[number - 1]
        choices = {choice["id"]: choice for choice in question["choices"]}
        if choice_id not in choices:
            parser.error(f"Choose one of {', '.join(choices)} for question {number}.")
        answered.add(number)
        skill = question["skill"]
        skill_attempts[skill] += 1
        if choice_id == question["correct_choice_id"]:
            skill_correct[skill] += 1

        misconception = choices[choice_id].get("possible_misconception")
        if misconception is not None:
            group = evidence.setdefault(misconception["id"], [])
            group.append((number, misconception))

    print(f"উত্তর দেওয়া প্রশ্নের সংখ্যা: {len(answered)}")
    print(f"মোট সঠিক উত্তর: {skill_correct.total()}/{len(answered)}")
    for skill, attempts in sorted(skill_attempts.items()):
        print(f"{SKILL_NAMES_BN.get(skill, skill)}: {skill_correct[skill]}/{attempts}")
    if not evidence:
        print("দেওয়া উত্তরগুলোতে চিহ্নিত কোনো ভুলের ধরন দেখা যায়নি।")
    for observations in evidence.values():
        count = len(observations)
        questions = ", ".join(str(number) for number, _ in observations)
        if count == 1:
            print(f"\nএকটি উত্তরে সম্ভাব্য ভুল দেখা গেছে (প্রশ্ন {questions})।")
        else:
            print(f"\n{count}টি উত্তরে একই ধরনের ভুল দেখা গেছে (প্রশ্ন {questions})।")
        _, feedback = max(observations, key=lambda observation: observation[0])
        print(feedback["description"])
        if count > 1:
            print(f"ব্যাখ্যা: {feedback['explanation']}")
            print(f"আবার যাচাই: {feedback['reassessment']['question']}")


if __name__ == "__main__":
    main()
