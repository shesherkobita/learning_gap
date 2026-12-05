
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

# Preprocessing
preprocessor = ColumnTransformer([
    ("numeric", StandardScaler(), numeric_features),
    ("categorical",
     OneHotEncoder(handle_unknown="ignore"),
     categorical_features)
])

# Model
model = Pipeline([
    ("preprocessor", preprocessor),
    ("classifier", LogisticRegression(max_iter=1000))
])

# Train using complete training dataset
print("Training final Logistic Regression...")
model.fit(X_train, y_train)

# Predict probabilities
probabilities = model.predict_proba(X_test)[:, 1]

# Threshold selected using validation data
threshold = 0.70
predictions = (probabilities >= threshold).astype(int)

print("\nFINAL LOGISTIC REGRESSION RESULTS")
print("Selected threshold:", threshold)

print("Accuracy:", round(accuracy_score(y_test, predictions), 4))
print("Incorrect precision:",
      round(precision_score(y_test, predictions, pos_label=0), 4))
print("Incorrect recall:",
      round(recall_score(y_test, predictions, pos_label=0), 4))
print("Incorrect F1:",
      round(f1_score(y_test, predictions, pos_label=0), 4))
print("ROC-AUC:", round(roc_auc_score(y_test, probabilities), 4))

print("\nClassification Report:")
print(classification_report(y_test, predictions))

print("Confusion Matrix:")
print(confusion_matrix(y_test, predictions))

# Save model
joblib.dump(model, "logistic_final_model.pkl")

print("\nFinal model saved as logistic_final_model.pkl")
