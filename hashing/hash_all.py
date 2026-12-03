import json
import os
from hash_generator import generate_hash

INPUT = "logs/incidents.json"
OUTPUT = "logs/incident_hashes.json"

with open(INPUT, "r") as f:
    incidents = json.load(f)

hashes = []

for incident in incidents:

    h = generate_hash(incident)

    hashes.append({

        "incident_id": incident["incident_id"],

        "hash": h

    })

with open(OUTPUT, "w") as f:

    json.dump(hashes, f, indent=4)

print("Generated", len(hashes), "Hashes")