
import pandas as pd
import math

df = pd.read_csv("train_features.csv")

interactions = (
    df[["user_id", "order_id"]]
    .drop_duplicates()
    .sort_values(["user_id", "order_id"])
    .copy()
)

interactions["position"] = (
    interactions.groupby("user_id").cumcount()
)

interactions["total"] = (
    interactions.groupby("user_id")["order_id"]
    .transform("count")
)

# Reserve the latest 20% of training interactions for validation
interactions["validation_count"] = interactions["total"].apply(
    lambda n: max(1, math.ceil(n * 0.20)) if n >= 2 else 0
)

interactions["validation_start"] = (
    interactions["total"] - interactions["validation_count"]
)

interactions["split"] = "train"

interactions.loc[
    interactions["position"] >= interactions["validation_start"],
    "split"
] = "validation"

df = df.merge(
    interactions[["user_id", "order_id", "split"]],
    on=["user_id", "order_id"],
    how="left",
    validate="many_to_one"
)

train = df[df["split"] == "train"].drop(columns=["split"])
validation = df[df["split"] == "validation"].drop(columns=["split"])

train.to_csv("model_train.csv", index=False)
validation.to_csv("validation_features.csv", index=False)

print("VALIDATION SPLIT COMPLETED")
print("Model training shape:", train.shape)
print("Validation shape:", validation.shape)

print("\nTraining interactions:",
      train[["user_id", "order_id"]].drop_duplicates().shape[0])

print("Validation interactions:",
      validation[["user_id", "order_id"]].drop_duplicates().shape[0])

print("\nTraining correctness:")
print(train["correct"].value_counts(normalize=True).round(4))

print("\nValidation correctness:")
print(validation["correct"].value_counts(normalize=True).round(4))

print("\nSaved model_train.csv and validation_features.csv")
