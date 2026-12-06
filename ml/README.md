# ML component: next-answer prediction

This folder contains an ASSISTments next-answer prediction pipeline and a rule-based Bangla fractions prototype. The prediction models use earlier student and student-skill response history. The fractions prototype uses choice mappings from its own question bank.

## Bangla fractions demo

The [question bank](fractions_question_bank.json) contains six questions on addition, subtraction, and comparison. A mapped wrong choice is one observation of a possible misconception. When the same pattern appears on two or more questions, the quiz summary shows one worked explanation and a follow-up question in Bangla.

From the repository root in PowerShell, run the repeated comparison case and check its simulated follow-up answer:

```powershell
& '.\.venv\Scripts\python.exe' -X utf8 '.\ml\summarize_fraction_quiz.py' '1:b' '2:a' '3:a' '4:a' '5:b' '6:a'
& '.\.venv\Scripts\python.exe' -X utf8 '.\ml\demo_fraction_feedback.py' b --question 5 --follow-up '১/৮'
```

The [demo datasheet](fraction_demo_results.csv) contains 30 simulated responses. Use `QuestionNumber:SelectedChoice` from each demo ID to replay a case.

| Case | Score | Expected summary and follow-up |
| --- | --- | --- |
| DEMO-01 | 4/6 | Repeated comparison pattern with a correct follow-up answer |
| DEMO-02 | 5/6 | Single addition observation |
| DEMO-03 | 5/6 | Incorrect choice with no mapped pattern |
| DEMO-04 | 4/6 | Repeated subtraction pattern with a retry on the follow-up |
| DEMO-05 | 6/6 | All correct with no mapped pattern |

Run the regression checks with `& '.\.venv\Scripts\python.exe' -X utf8 '.\ml\check_fraction_question_bank.py'`. The fractions demo runs locally without a database. These simulated cases check the behavior of the rules and follow-up scoring. Evaluation with real students is future work.

### Live quiz handoff

1. Send the question `id`, prompt, and each choice's `id` and `text` to the quiz screen. Keep `correct_choice_id`, misconception mappings, and follow-up answer keys on the server until scoring. Save each submission as a question ID and selected choice ID. The terminal demo uses question numbers for convenience, while the question IDs stay stable if the bank is reordered.
2. On submission, validate the choice against its question and accept each question at most once per attempt. Compare it with `correct_choice_id` to score the response. Count correct and attempted questions by `skill`.
3. Group only mapped wrong answers by `possible_misconception.id`. Report the supporting question IDs. With one observation, show the possible pattern. With two or more, show one Bangla explanation and one `reassessment.question`. The terminal summary chooses the feedback from the last matching question in bank order.
4. Check the follow-up fraction against `reassessment.expected_answer` using exact fraction equality. Accept Bangla digits and equivalent fractions. The current demo scores the final fraction, and a teacher can review the student's written reasoning.

Use **DEMO-01** for a first integration check. Selecting `a` on `fractions-compare-unit-fractions-01` and `b` on `fractions-compare-unit-fractions-02` should yield two observations of the same possible misconception and one follow-up comparing `১/৮` with `১/১০`. The follow-up should accept `১/৮` and `2/16`.

## Data

ASSISTments 2009-2010 Skill Builder dataset, corrected version.
Official page: https://sites.google.com/site/assistmentsdata/home/2009-2010-assistment-data/skill-builder-data-2009-2010

The repository includes the cleaned and feature CSVs, chronological train/test and validation splits, and an aggregate skill report. The raw source CSV is available separately from the data provider. To rebuild the cleaned file, place the skill-row source in this folder as `skill_builder_data_corrected.csv`, or pass its path to `make_clean.py` as an argument. The cleaning script requires the source to have one `skill_id` per row.

The two Random Forest model files use Git LFS. Run `git lfs pull` from the repository root after cloning if the model files were downloaded as pointers.

## Requirements

Python packages: pandas, scikit-learn, joblib

## Order of the scripts

1. `inspect_skillbuilder.py` loads the data and prints its shape.
2. `check_skillbuilder.py` checks missing values and repeated rows.
3. `make_clean.py` keeps main problems that have a skill and saves `skill_builder_cleaned.csv`.
4. `make_features.py` builds features from earlier attempts and saves `skill_builder_features.csv`.
5. `train_baseline.py` compares an always-correct baseline with Logistic Regression.
6. `train_with_skill.py` compares skill-only, history-only and combined models.
7. `check_mastery.py` checks how often sequences end after three correct answers in a row.
8. `train_final.py` compares the baseline, Logistic Regression and Gradient Boosting.
9. `save_model.py` trains Gradient Boosting on all rows and saves `skill_model.joblib`.
10. `predict_demo.py` loads the saved model and gives the chance that the next answer is correct.

## Limitations

- The data comes from US students, not the Bangladeshi NCTB curriculum.
- It has no question text or misconception labels, so the model estimates correctness only. It does not detect misconceptions.
- Students often stop a skill after three correct answers in a row, which may affect the model.
