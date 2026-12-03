import json
import os

INCIDENT_FILE = "logs/incidents.json"

def save_incident(record):

    if os.path.exists(INCIDENT_FILE):

        with open(INCIDENT_FILE, "r") as f:
            incidents = json.load(f)

    else:

        incidents = []

    incidents.append(record)

    with open(INCIDENT_FILE, "w") as f:

        json.dump(
            incidents,
            f,
            indent=4
        )