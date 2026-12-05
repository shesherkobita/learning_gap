
import pandas as pd
import math

# Load feature dataset
df = pd.read_csv("skill_builder_features.csv")

# Get unique student interactions
interactions = (
    df[["user_id", "order_id"]]
    .drop_duplicates()
    .sort_values(["user_id", "order_id"])
    .copy()
)

# Calculate each student's interaction position
interactions["position"] = (
    interactions.groupby("user_id").cumcount()
)

interactions["total_interactions"] = (
    interactions.groupby("user_id")["order_id"]
    .transform("count")
)

# Reserve the latest 20% for testing
# Students with only one interaction remain in training
interactions["test_count"] = interactions[
    "total_interactions"
].apply(
    lambda n: max(1, math.ceil(n * 0.20)) if n >= 2 else 0
)

interactions["test_start"] = (
    interactions["total_interactions"]
    - interactions["test_count"]
)

# Identify training and testing interactions
interactions["split"] = "train"

interactions.loc[
    interactions["position"] >= interactions["test_start"],
    "split"
] = "test"

# Map split assignment back to all skill rows
df = df.merge(
    interactions[["user_id", "order_id", "split"]],
    on=["user_id", "order_id"],
    how="left",
    validate="many_to_one"
)

train_df = df[df["split"] == "train"].copy()
test_df = df[df["split"] == "test"].copy()

# Verify no interaction appears in both datasets
train_keys = set(
    zip(train_df["user_id"], train_df["order_id"])
)

test_keys = set(
    zip(test_df["user_id"], test_df["order_id"])
)

overlap = train_keys.intersection(test_keys)

# Save datasets
train_df.drop(columns=["split"]).to_csv(
    "train_features.csv", index=False
)

test_df.drop(columns=["split"]).to_csv(
    "test_features.csv", index=False
)

# Report
print("CHRONOLOGICAL SPLIT COMPLETED")

print("\nTraining shape:", train_df.shape)
print("Testing shape:", test_df.shape)

print("\nTraining target distribution:")
print(train_df["correct"].value_counts(normalize=True).round(4))

print("\nTesting target distribution:")
print(test_df["correct"].value_counts(normalize=True).round(4))

print("\nTraining interactions:", len(train_keys))
print("Testing interactions:", len(test_keys))
print("Interaction overlap:", len(overlap))

print("\nSaved:")
print("train_features.csv")
print("test_features.csv")
