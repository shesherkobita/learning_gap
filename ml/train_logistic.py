
import pandas as pd
import joblib

from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import StandardScaler, OneHotEncoder
from sklearn.pipeline import Pipeline
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    roc_auc_score,
    classification_report,
    confusion_matrix
)

# Load datasets
train_df = pd.read_csv("train_features.csv")
test_df = pd.read_csv("test_features.csv")

# Historical numerical features
numeric_features = [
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

# Skill ID is categorical, not a continuous measurement
categorical_features = ["skill_id"]

features = numeric_features + categorical_features

X_train = train_df[features]
y_train = train_df["correct"]

X_test = test_df[features]
y_test = test_df["correct"]

# Preprocessing
preprocessor = ColumnTransformer(
    transformers=[
        ("numeric", StandardScaler(), numeric_features),
        (
            "categorical",
            OneHotEncoder(handle_unknown="ignore"),
            categorical_features
        )
    ]
)

# Logistic Regression pipeline
model = Pipeline(
    steps=[
        ("preprocessor", preprocessor),
        ("classifier", LogisticRegression(max_iter=1000))
    ]
)

# Train
print("Training Logistic Regression...")
model.fit(X_train, y_train)

# Predict
predictions = model.predict(X_test)
probabilities = model.predict_proba(X_test)[:, 1]

# Evaluate
print("\nLOGISTIC REGRESSION RESULTS")

print("Accuracy:", round(accuracy_score(y_test, predictions), 4))
print("Precision:", round(precision_score(y_test, predictions), 4))
print("Recall:", round(recall_score(y_test, predictions), 4))
print("F1-score:", round(f1_score(y_test, predictions), 4))
print("ROC-AUC:", round(roc_auc_score(y_test, probabilities), 4))

print("\nClassification Report:")
print(classification_report(y_test, predictions))

print("Confusion Matrix:")
print(confusion_matrix(y_test, predictions))

# Majority-class baseline
baseline_accuracy = (y_test == 1).mean()

print("\nMajority-class baseline accuracy:",
      round(baseline_accuracy, 4))

# Save model
joblib.dump(model, "logistic_model.pkl")

print("\nModel saved as logistic_model.pkl")
