import os
import sys
import pandas as pd
import joblib

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(PROJECT_ROOT)

from incident.generate_incident import save_incident

# Load trained model
model = joblib.load("ai/random_forest_model.pkl")

# Load dataset
df = pd.read_csv("dataset/live_sensor_data.csv")

features = [
    "temperature",
    "vibration",
    "acoustic",
    "current"
]

print("=" * 70)
print("STRIKE EDGE NODE")
print("=" * 70)

incident_count = 0

for index, row in df.iterrows():

    sample = pd.DataFrame(
        [row[features]],
        columns=features
    )

    prediction = model.predict(sample)[0]

    if prediction == 1:

        incident_count += 1

        # AI confidence
        probability = model.predict_proba(sample)[0]
        confidence = float(max(probability) * 100)

        incident = {

            "incident_id": f"INC{incident_count:04}",

            "timestamp": row["timestamp"],

            "machine_id": row["machine_id"],

            "production_line": "LINE-A",

            "temperature": float(row["temperature"]),

            "vibration": float(row["vibration"]),

            "acoustic": float(row["acoustic"]),

            "current": float(row["current"]),

            "fault_probability": round(confidence, 2),

            "model_version": "RF_v1.0",

            "status": "FAULT"

        }

        save_incident(incident)

        print(
            f"Incident Saved : {incident['incident_id']} | "
            f"Confidence : {confidence:.2f}%"
        )

print("\n")
print("=" * 70)
print("Total Fault Incidents :", incident_count)
print("=" * 70)