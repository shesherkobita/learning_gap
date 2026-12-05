
import pandas as pd
import joblib

from sklearn.metrics import (
    precision_score,
    recall_score,
    f1_score,
    confusion_matrix
)

test_df = pd.read_csv("test_features.csv")
model = joblib.load("logistic_model.pkl")

features = [
    "student_previous_count",
    "student_previous_correct",
    "student_previous_accuracy",
    "student_previous_attempts",
    "student_previous_hints",
    "student_previous_avg_time",
    "skill_previous_count",
    "skill_previous_correct",
    "skill_previous_accuracy",
    "skill_id"
]

X_test = test_df[features]
y_test = test_df["correct"]

# Probability of a correct response
probabilities = model.predict_proba(X_test)[:, 1]

print("THRESHOLD ANALYSIS")
print("Class 0 = Incorrect response")
print("Class 1 = Correct response\n")

for threshold in [0.50, 0.55, 0.60, 0.65, 0.70]:

    # Predict incorrect if probability of correct is below threshold
    predictions = (probabilities >= threshold).astype(int)

    print(f"\nThreshold: {threshold}")

    print(
        "Incorrect response recall:",
        round(recall_score(y_test, predictions, pos_label=0), 4)
    )

    print(
        "Incorrect response precision:",
        round(precision_score(y_test, predictions, pos_label=0), 4)
    )

    print(
        "Incorrect response F1:",
        round(f1_score(y_test, predictions, pos_label=0), 4)
    )

    print("Confusion matrix:")
    print(confusion_matrix(y_test, predictions))
