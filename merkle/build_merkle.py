import json
import hashlib

INPUT = "logs/batches.json"
OUTPUT = "logs/merkle_roots.json"


def sha256(data):
    return hashlib.sha256(data.encode()).hexdigest()


def build_merkle_tree(hash_list):

    if len(hash_list) == 0:
        return None

    current_level = hash_list.copy()

    while len(current_level) > 1:

        if len(current_level) % 2 != 0:
            current_level.append(current_level[-1])

        next_level = []

        for i in range(0, len(current_level), 2):

            combined = current_level[i] + current_level[i + 1]

            parent = sha256(combined)

            next_level.append(parent)

        current_level = next_level

    return current_level[0]


with open(INPUT, "r") as f:
    batches = json.load(f)

roots = []

for batch in batches:

    hash_list = []

    for record in batch["records"]:

        hash_list.append(record["hash"])

    root = build_merkle_tree(hash_list)

    roots.append({

        "batch_id": batch["batch_id"],

        "machine_id":batch["machine_id"],

        "production_line":batch["production_line"],

        "timestamp":batch["timestamp"],

        "total_incidents":batch["total_incidents"],

        "critical_incidents":batch["critical_incidents"],

        "risk_level":batch["risk_level"],

        "average_confidence":batch["average_confidence"],

        "model_version":batch["model_version"],

        "merkle_root":root

    })

with open(OUTPUT, "w") as f:

    json.dump(roots, f, indent=4)

print("="*60)
print("Merkle Roots Generated Successfully")
print("="*60)

for r in roots:
    print(r["batch_id"], ":", r["merkle_root"][:25], "...")