
import pandas as pd
import joblib

from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder
from sklearn.pipeline import Pipeline
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    roc_auc_score,
    confusion_matrix
)

# Load training and validation data
train_df = pd.read_csv("model_train.csv")
val_df = pd.read_csv("validation_features.csv")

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

X_val = val_df[features]
y_val = val_df["correct"]

# Preprocessing
preprocessor = ColumnTransformer([
    ("numeric", "passthrough", numeric_features),
    ("categorical",
     OneHotEncoder(handle_unknown="ignore"),
     categorical_features)
])

# Random Forest model
model = Pipeline([
    ("preprocessor", preprocessor),
    ("classifier", RandomForestClassifier(
        n_estimators=200,
        max_depth=20,
        min_samples_leaf=5,
        class_weight="balanced",
        random_state=42,
        n_jobs=-1
    ))
])

# Train
print("Training Random Forest...")
model.fit(X_train, y_train)

# Predict probabilities
probabilities = model.predict_proba(X_val)[:, 1]

print("\nRANDOM FOREST VALIDATION RESULTS")
print("Class 0 = Incorrect response\n")

for threshold in [0.40, 0.45, 0.50, 0.55, 0.60]:

    predictions = (probabilities >= threshold).astype(int)

    print(f"\nThreshold: {threshold}")

    print("Accuracy:",
          round(accuracy_score(y_val, predictions), 4))

    print("Incorrect precision:",
          round(precision_score(
              y_val, predictions, pos_label=0, zero_division=0
          ), 4))

    print("Incorrect recall:",
          round(recall_score(
              y_val, predictions, pos_label=0
          ), 4))

    print("Incorrect F1:",
          round(f1_score(
              y_val, predictions, pos_label=0
          ), 4))

    print("Confusion matrix:")
    print(confusion_matrix(y_val, predictions))

print("\nROC-AUC:",
      round(roc_auc_score(y_val, probabilities), 4))

# Save validation-trained model
joblib.dump(model, "random_forest_validation_model.pkl")

print("\nRandom Forest validation model saved.")
