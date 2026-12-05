
import pandas as pd

df = pd.read_csv("skill_builder_features.csv")

print("DATASET SHAPE:", df.shape)

print("\nTARGET DISTRIBUTION:")
print(df["correct"].value_counts())

print("\nTARGET PERCENTAGE:")
print(
    (df["correct"].value_counts(normalize=True) * 100).round(2)
)

print("\nFEATURE COLUMNS:")
print(df.columns.tolist())

print("\nMISSING VALUES:")
print(df.isnull().sum())

print("\nCHRONOLOGICAL ORDER CHECK:")

df = df.sort_values(["user_id", "order_id"])

is_sorted = df.groupby("user_id")["order_id"].apply(
    lambda x: x.is_monotonic_increasing
)

print("Students with chronological order:", is_sorted.sum())
print("Total students:", len(is_sorted))

print("\nTRAINING DATA INSPECTION COMPLETED")
