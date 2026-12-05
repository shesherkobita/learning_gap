
import pandas as pd
import matplotlib.pyplot as plt
from pathlib import Path

# Load cleaned dataset
folder = Path(__file__).parent
df = pd.read_csv(folder / "skill_builder_cleaned.csv")

print("EDA STARTED")
print("=" * 50)

# 1. Student response distribution
student_counts = df.groupby("user_id").size()

print("\nStudent response statistics:")
print(student_counts.describe())

plt.figure(figsize=(9, 5))
plt.hist(student_counts, bins=50, edgecolor="black")
plt.title("Distribution of Responses per Student")
plt.xlabel("Number of Responses")
plt.ylabel("Number of Students")
plt.tight_layout()
plt.savefig(folder / "eda_student_responses.png")
plt.show()

# 2. Top 10 most practiced mathematical skills
top_skills = df["skill_name"].value_counts().head(10)

print("\nTop 10 skills:")
print(top_skills)

plt.figure(figsize=(10, 6))
top_skills.sort_values().plot(kind="barh")
plt.title("Top 10 Most Practiced Mathematical Skills")
plt.xlabel("Number of Responses")
plt.ylabel("Mathematical Skill")
plt.tight_layout()
plt.savefig(folder / "eda_top_skills.png")
plt.show()

# 3. Correctness distribution
correct_counts = df["correct"].value_counts().sort_index()

print("\nCorrectness counts:")
print(correct_counts)

plt.figure(figsize=(7, 5))
plt.bar(
    ["Incorrect", "Correct"],
    [correct_counts.get(0, 0), correct_counts.get(1, 0)]
)
plt.title("Student Answer Correctness Distribution")
plt.ylabel("Number of Responses")
plt.tight_layout()
plt.savefig(folder / "eda_correctness.png")
plt.show()

# 4. Accuracy by mathematical skill
skill_accuracy = (
    df.groupby("skill_name")
    .agg(
        total_responses=("correct", "count"),
        accuracy=("correct", "mean")
    )
)

# Only include skills with at least 100 responses
skill_accuracy = skill_accuracy[
    skill_accuracy["total_responses"] >= 100
]

skill_accuracy = skill_accuracy.sort_values("accuracy")

print("\n10 skills with lowest accuracy:")
print(skill_accuracy.head(10))

print("\n10 skills with highest accuracy:")
print(skill_accuracy.tail(10).sort_values("accuracy", ascending=False))

plt.figure(figsize=(10, 6))
skill_accuracy.head(10)["accuracy"].mul(100).sort_values().plot(
    kind="barh"
)
plt.title("10 Mathematical Skills with Lowest Accuracy")
plt.xlabel("Accuracy (%)")
plt.ylabel("Mathematical Skill")
plt.tight_layout()
plt.savefig(folder / "eda_lowest_skill_accuracy.png")
plt.show()

# 5. Investigate repeated order IDs
repeated = df[df.duplicated("order_id", keep=False)]

print("\nRepeated order ID investigation:")
print("Rows with repeated order IDs:", len(repeated))
print(
    "Repeated IDs associated with multiple skills:",
    (repeated.groupby("order_id")["skill_id"].nunique() > 1).sum()
)

print("\nEDA COMPLETED")

# Detailed skill performance report

skill_report = (
    df.groupby(["skill_id", "skill_name"])
    .agg(
        total_responses=("correct", "count"),
        correct_responses=("correct", "sum"),
        accuracy=("correct", "mean"),
        students=("user_id", "nunique")
    )
    .reset_index()
)

skill_report["accuracy"] = (
    skill_report["accuracy"] * 100
).round(2)

print("\n10 skills with lowest accuracy (minimum 100 responses):")

print(
    skill_report[skill_report["total_responses"] >= 100]
    .sort_values("accuracy")
    .head(10)
    .to_string(index=False)
)

print("\n10 skills with highest accuracy (minimum 100 responses):")

print(
    skill_report[skill_report["total_responses"] >= 100]
    .sort_values("accuracy", ascending=False)
    .head(10)
    .to_string(index=False)
)

# Save report
skill_report.to_csv(
    folder / "skill_performance_report.csv",
    index=False
)

print("\nSaved skill_performance_report.csv")
