import json
import hashlib

INPUT = "logs/batches.json"
OUTPUT = "logs/merkle_proofs.json"

def sha256(x):
    return hashlib.sha256(x.encode()).hexdigest()


def generate_proof(hash_list, index):

    proof = []

    level = hash_list.copy()

    idx = index

    while len(level) > 1:

        if len(level) % 2 == 1:
            level.append(level[-1])

        sibling = idx ^ 1

        proof.append(level[sibling])

        next_level = []

        for i in range(0, len(level), 2):

            parent = sha256(level[i] + level[i+1])

            next_level.append(parent)

        idx //= 2

        level = next_level

    return proof


with open(INPUT) as f:

    batches = json.load(f)

all_proofs = []

for batch in batches:

    hashes = [r["hash"] for r in batch["records"]]

    for i, record in enumerate(batch["records"]):

        proof = generate_proof(hashes, i)

        all_proofs.append({

            "incident_id": record["incident_id"],

            "batch_id": batch["batch_id"],

            "proof": proof

        })

with open(OUTPUT,"w") as f:

    json.dump(all_proofs,f,indent=4)

print("Generated",len(all_proofs),"Merkle Proofs")