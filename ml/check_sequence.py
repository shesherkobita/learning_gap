
import pandas as pd
from pathlib import Path

folder = Path(__file__).parent
df = pd.read_csv(folder / "skill_builder_cleaned.csv")

print("DATASET SEQUENCE CHECK")
print("-" * 50)

# Check repeated order IDs
repeated = df[df.duplicated("order_id", keep=False)]

print("\nRepeated order ID rows:", len(repeated))
print("Number of repeated order IDs:", repeated["order_id"].nunique())

print("\nSample repeated order IDs:")
print(
    repeated.sort_values("order_id")
    .head(15)
    .to_string(index=False)
)

# Check whether order_id increases within each student
student_order = df.sort_values(["user_id", "order_id"])

order_check = student_order.groupby("user_id")["order_id"].apply(
    lambda x: x.is_monotonic_increasing
)

print("\nStudents with increasing order IDs:", order_check.sum())
print("Total students:", len(order_check))

# Check opportunity sequence within each student and skill
skill_order = df.sort_values(["user_id", "skill_id", "opportunity"])

opportunity_check = skill_order.groupby(
    ["user_id", "skill_id"]
)["opportunity"].apply(
    lambda x: x.is_monotonic_increasing
)

print("\nStudent-skill sequences in increasing opportunity order:",
      opportunity_check.sum())
print("Total student-skill pairs:", len(opportunity_check))
