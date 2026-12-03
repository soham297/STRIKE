import json
import os

BATCH_SIZE = 20

INCIDENT_FILE = "logs/incidents.json"
HASH_FILE = "logs/incident_hashes.json"

OUTPUT = "logs/batches.json"


# -------------------------------------------------
# Risk Level Calculation
# -------------------------------------------------
def calculate_risk(total_faults):

    if total_faults <= 2:
        return "LOW"

    elif total_faults <= 5:
        return "MEDIUM"

    else:
        return "HIGH"


# -------------------------------------------------
# Load Incident Records
# -------------------------------------------------
with open(INCIDENT_FILE, "r") as f:
    incidents = json.load(f)


# -------------------------------------------------
# Load Incident Hashes
# -------------------------------------------------
with open(HASH_FILE, "r") as f:
    hashes = json.load(f)


# -------------------------------------------------
# Merge Incident + Hash
# -------------------------------------------------
combined_records = []

for incident, hash_record in zip(incidents, hashes):

    record = incident.copy()

    record["hash"] = hash_record["hash"]

    combined_records.append(record)


# -------------------------------------------------
# Create Batches
# -------------------------------------------------
batches = []

batch_number = 1

for i in range(0, len(combined_records), BATCH_SIZE):

    batch_records = combined_records[i:i + BATCH_SIZE]

    total_incidents = len(batch_records)

    critical_incidents = len(batch_records)

    avg_confidence = sum(
        r["fault_probability"]
        for r in batch_records
    ) / total_incidents

    risk = calculate_risk(critical_incidents)

    batch = {

        # =====================================
        # Batch Information
        # =====================================
        "batch_id": f"BATCH{batch_number:03}",

        # =====================================
        # Forensic Metadata
        # =====================================
        "start_index": i,

        "end_index": i + total_incidents - 1,

        "incident_count": total_incidents,

        "first_incident_id": batch_records[0]["incident_id"],

        "last_incident_id": batch_records[-1]["incident_id"],

        "incident_ids": [
            record["incident_id"]
            for record in batch_records
        ],

        # =====================================
        # Audit Metadata
        # =====================================
        "machine_id": batch_records[0]["machine_id"],

        "production_line": batch_records[0]["production_line"],

        "timestamp": batch_records[-1]["timestamp"],

        "total_incidents": total_incidents,

        "critical_incidents": critical_incidents,

        "risk_level": risk,

        "average_confidence": round(avg_confidence, 2),

        "model_version": batch_records[0]["model_version"],

        # =====================================
        # Original Incident Records
        # =====================================
        "records": batch_records

    }

    batches.append(batch)

    batch_number += 1


# -------------------------------------------------
# Save
# -------------------------------------------------
with open(OUTPUT, "w") as f:

    json.dump(batches, f, indent=4)


print("=" * 60)
print("Industrial Audit Batches Created Successfully")
print("Total Batches :", len(batches))
print("=" * 60)