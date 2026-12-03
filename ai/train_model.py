import pandas as pd
import joblib

from sklearn.model_selection import train_test_split
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix
)

# Load dataset
df = pd.read_csv("dataset/selected_dataset.csv")

# Features (Input)
X = df[
    [
        "temperature",
        "vibration",
        "acoustic",
        "current"
    ]
]

# Target (Output)
y = df["label"]

# Train-Test Split (80% train, 20% test)
X_train, X_test, y_train, y_test = train_test_split(
    X,
    y,
    test_size=0.20,
    random_state=42
)

# Create Random Forest Model
model = RandomForestClassifier(
    n_estimators=100,
    random_state=42
)

# Train the model
model.fit(X_train, y_train)

# Predict on test data
predictions = model.predict(X_test)

# Accuracy
accuracy = accuracy_score(y_test, predictions)

print("="*50)
print("STRIKE AI MODEL")
print("="*50)

print("\nAccuracy : {:.2f}%".format(accuracy*100))

print("\nClassification Report\n")
print(classification_report(y_test, predictions))

print("\nConfusion Matrix\n")
print(confusion_matrix(y_test, predictions))

# Save the trained model
joblib.dump(model, "ai/random_forest_model.pkl")

print("\nModel Saved Successfully.")