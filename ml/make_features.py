
import pandas as pd
from pathlib import Path

folder = Path(__file__).parent

# Load cleaned dataset
df = pd.read_csv(folder / "skill_builder_cleaned.csv")

print("Loaded dataset:", df.shape)

# Sort chronologically within each student
df = df.sort_values(
    ["user_id", "order_id", "skill_id"]
).reset_index(drop=True)

# --------------------------------------------------
# PART 1: STUDENT-LEVEL HISTORY
# --------------------------------------------------

# One row per actual problem interaction
interactions = (
    df.groupby(["user_id", "order_id"], as_index=False)
    .agg(
        problem_id=("problem_id", "first"),
        correct=("correct", "first"),
        attempt_count=("attempt_count", "first"),
        ms_first_response=("ms_first_response", "first"),
        hint_count=("hint_count", "first")
    )
)

interactions = interactions.sort_values(
    ["user_id", "order_id"]
).reset_index(drop=True)

# Previous interaction count
interactions["student_previous_count"] = (
    interactions.groupby("user_id").cumcount()
)

# Previous correct answers
interactions["student_previous_correct"] = (
    interactions.groupby("user_id")["correct"]
    .transform(lambda x: x.shift(1).fillna(0).cumsum())
)

# Previous accuracy
interactions["student_previous_accuracy"] = (
    interactions["student_previous_correct"]
    / interactions["student_previous_count"].replace(0, pd.NA)
)

# Previous attempts
interactions["student_previous_attempts"] = (
    interactions.groupby("user_id")["attempt_count"]
    .transform(lambda x: x.shift(1).fillna(0).cumsum())
)

# Previous hint usage
interactions["student_previous_hints"] = (
    interactions.groupby("user_id")["hint_count"]
    .transform(lambda x: x.shift(1).fillna(0).cumsum())
)

# Previous response time
interactions["student_previous_avg_time"] = (
    interactions.groupby("user_id")["ms_first_response"]
    .transform(lambda x: x.shift(1).expanding().mean())
)

# --------------------------------------------------
# PART 2: STUDENT-SKILL HISTORY
# --------------------------------------------------

df = df.sort_values(
    ["user_id", "skill_id", "order_id"]
).reset_index(drop=True)

df["skill_previous_count"] = (
    df.groupby(["user_id", "skill_id"]).cumcount()
)

df["skill_previous_correct"] = (
    df.groupby(["user_id", "skill_id"])["correct"]
    .transform(lambda x: x.shift(1).fillna(0).cumsum())
)

df["skill_previous_accuracy"] = (
    df["skill_previous_correct"]
    / df["skill_previous_count"].replace(0, pd.NA)
)

# --------------------------------------------------
# PART 3: MERGE HISTORY FEATURES
# --------------------------------------------------

student_features = [
    "user_id",
    "order_id",
    "student_previous_count",
    "student_previous_correct",
    "student_previous_accuracy",
    "student_previous_attempts",
    "student_previous_hints",
    "student_previous_avg_time"
]

df = df.merge(
    interactions[student_features],
    on=["user_id", "order_id"],
    how="left",
    validate="many_to_one"
)

# First response in a student's history has no previous accuracy.
# Use zero as a neutral starting value and retain the count feature.
df["student_previous_accuracy"] = (
    df["student_previous_accuracy"].fillna(0)
)

df["skill_previous_accuracy"] = (
    df["skill_previous_accuracy"].fillna(0)
)

df["student_previous_avg_time"] = (
    df["student_previous_avg_time"].fillna(0)
)

# --------------------------------------------------
# PART 4: FINAL DATASET
# --------------------------------------------------

feature_columns = [
    "user_id",
    "order_id",
    "problem_id",
    "skill_id",
    "correct",
    "student_previous_count",
    "student_previous_correct",
    "student_previous_accuracy",
    "student_previous_attempts",
    "student_previous_hints",
    "student_previous_avg_time",
    "skill_previous_count",
    "skill_previous_correct",
    "skill_previous_accuracy"
]

features = df[feature_columns].copy()

# Save ML-ready dataset
output_path = folder / "skill_builder_features.csv"

features.to_csv(output_path, index=False)

print("\nFEATURE ENGINEERING COMPLETED")
print("Feature dataset shape:", features.shape)
print("Unique students:", features["user_id"].nunique())
print("Unique skills:", features["skill_id"].nunique())

print("\nFeature columns:")
print(features.columns.tolist())

print("\nMissing values:")
print(features.isnull().sum())

print("\nSample feature records:")
print(features.head(10).to_string(index=False))

print("\nSaved:", output_path)
