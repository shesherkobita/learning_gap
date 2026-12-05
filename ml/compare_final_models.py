
import pandas as pd
import joblib

from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import StandardScaler, OneHotEncoder
from sklearn.pipeline import Pipeline
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    roc_auc_score
)

# Load datasets
train_df = pd.read_csv("train_features.csv")
test_df = pd.read_csv("test_features.csv")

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

categorical_features = ["skill_id"]
features = numeric_features + categorical_features

X_train = train_df[features]
y_train = train_df["correct"]

X_test = test_df[features]
y_test = test_df["correct"]

# Logistic Regression preprocessing
log_preprocessor = ColumnTransformer([
    ("numeric", StandardScaler(), numeric_features),
    ("categorical",
     OneHotEncoder(handle_unknown="ignore"),
     categorical_features)
])

logistic_model = Pipeline([
    ("preprocessor", log_preprocessor),
    ("classifier", LogisticRegression(max_iter=1000))
])

# Random Forest preprocessing
rf_preprocessor = ColumnTransformer([
    ("numeric", "passthrough", numeric_features),
    ("categorical",
     OneHotEncoder(handle_unknown="ignore"),
     categorical_features)
])

random_forest_model = Pipeline([
    ("preprocessor", rf_preprocessor),
    ("classifier", RandomForestClassifier(
        n_estimators=200,
        max_depth=20,
        min_samples_leaf=5,
        class_weight="balanced",
        random_state=42,
        n_jobs=-1
    ))
])

models = [
    ("Logistic Regression", logistic_model, 0.70),
    ("Random Forest", random_forest_model, 0.55)
]

print("FINAL MODEL COMPARISON")
print("Class 0 = Incorrect response")
print("Class 1 = Correct response")

for name, model, threshold in models:

    print(f"\nTraining {name}...")
    model.fit(X_train, y_train)

    probabilities = model.predict_proba(X_test)[:, 1]
    predictions = (probabilities >= threshold).astype(int)

    print(f"\n{name}")
    print("Threshold:", threshold)

    print("Accuracy:",
          round(accuracy_score(y_test, predictions), 4))

    print("Incorrect precision:",
          round(precision_score(
              y_test, predictions, pos_label=0, zero_division=0
          ), 4))

    print("Incorrect recall:",
          round(recall_score(
              y_test, predictions, pos_label=0
          ), 4))

    print("Incorrect F1:",
          round(f1_score(
              y_test, predictions, pos_label=0
          ), 4))

    print("ROC-AUC:",
          round(roc_auc_score(y_test, probabilities), 4))

    if name == "Logistic Regression":
        joblib.dump(model, "logistic_final_model.pkl")
    else:
        joblib.dump(model, "random_forest_final_model.pkl")

    print("Model saved successfully.")

print("\nFINAL COMPARISON COMPLETED.")
