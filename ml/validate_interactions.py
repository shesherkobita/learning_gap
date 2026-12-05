
import pandas as pd

df = pd.read_csv("skill_builder_cleaned.csv")

# Check whether each student interaction has consistent values
checks = [
    "problem_id",
    "correct",
    "attempt_count",
    "ms_first_response",
    "hint_count"
]

print("INTERACTION CONSISTENCY CHECK")

for col in checks:
    counts = df.groupby(["user_id", "order_id"])[col].nunique(dropna=False)
    inconsistent = (counts > 1).sum()

    print(f"{col}: {inconsistent} inconsistent interactions")

# Check duplicate student-skill interactions
duplicates = df.duplicated(
    subset=["user_id", "skill_id", "order_id"]
).sum()

print("\nDuplicate student-skill-order combinations:", duplicates)

# Count interactions associated with multiple skills
skills_per_interaction = df.groupby(
    ["user_id", "order_id"]
)["skill_id"].nunique()

multi_skill = (skills_per_interaction > 1).sum()

print("Interactions associated with multiple skills:", multi_skill)

print("\nValidation completed.")
