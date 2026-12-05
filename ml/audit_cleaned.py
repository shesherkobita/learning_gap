
import pandas as pd
from pathlib import Path

folder = Path(__file__).parent
file_path = folder / "skill_builder_cleaned.csv"

df = pd.read_csv(file_path)

print("CLEANED DATASET AUDIT")
print("-" * 40)

print("Rows:", len(df))
print("Students:", df["user_id"].nunique())
print("Unique problems:", df["problem_id"].nunique())
print("Unique skills:", df["skill_id"].nunique())
print("Unique order IDs:", df["order_id"].nunique())

print("\nRepeated order IDs:")
print(df["order_id"].duplicated().sum())

print("\nExact duplicate rows:")
print(df.duplicated().sum())

print("\nTop 10 skills by number of records:")
print(df["skill_name"].value_counts().head(10))

print("\nRecords per student (summary):")
print(df.groupby("user_id").size().describe())

print("\nCorrectness distribution:")
print(df["correct"].value_counts(normalize=True))
