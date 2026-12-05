
import pandas as pd
from pathlib import Path

# Load cleaned dataset from the current ml folder
folder = Path(__file__).parent
file_path = folder / "skill_builder_cleaned.csv"

df = pd.read_csv(file_path)

print("Dataset loaded successfully")
print("Rows:", len(df))
print("Students:", df["user_id"].nunique())
print("Skills:", df["skill_id"].nunique())

# Calculate performance for each mathematical skill
skill_report = (
    df.groupby(["skill_id", "skill_name"])
    .agg(
        total_responses=("correct", "count"),
        correct_responses=("correct", "sum"),
        students=("user_id", "nunique")
    )
    .reset_index()
)

skill_report["accuracy"] = (
    skill_report["correct_responses"]
    / skill_report["total_responses"] * 100
).round(2)

# Ignore skills with fewer than 100 responses for this comparison
reliable_skills = skill_report[
    skill_report["total_responses"] >= 100
].copy()

print("\n--- 10 LOWEST ACCURACY SKILLS ---")

print(
    reliable_skills.sort_values("accuracy")
    .head(10)
    .to_string(index=False)
)

print("\n--- 10 HIGHEST ACCURACY SKILLS ---")

print(
    reliable_skills.sort_values(
        "accuracy", ascending=False
    )
    .head(10)
    .to_string(index=False)
)

# Save complete report
output_path = folder / "skill_performance_report.csv"
skill_report.to_csv(output_path, index=False)

print("\nReport saved to:", output_path)
