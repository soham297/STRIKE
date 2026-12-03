import json
import hashlib
from web3 import Web3

# --------------------------------------------------
# Blockchain Connection
# --------------------------------------------------

GANACHE = "http://127.0.0.1:8545"

w3 = Web3(Web3.HTTPProvider(GANACHE))

print("="*70)
print("INDUSTRIAL FORENSIC VERIFICATION")
print("="*70)

if not w3.is_connected():
    print("Ganache Not Connected")
    exit()

# --------------------------------------------------
# Contract
# --------------------------------------------------

CONTRACT_ADDRESS = "0x5901349986534E059845472AFB270b9117668C30"

with open(
    "artifacts/contracts/IndustrialAudit.sol/IndustrialAudit.json",
    "r"
) as f:

    artifact = json.load(f)

abi = artifact["abi"]

contract = w3.eth.contract(
    address=CONTRACT_ADDRESS,
    abi=abi
)

# --------------------------------------------------
# Read Incident Logs
# --------------------------------------------------

with open("logs/incidents.json","r") as f:
    incidents = json.load(f)

# --------------------------------------------------
# SHA256 Function
# --------------------------------------------------

def sha256(record):

    data = json.dumps(
        record,
        sort_keys=True
    )

    return hashlib.sha256(
        data.encode()
    ).hexdigest()

# --------------------------------------------------
# Merkle Function
# --------------------------------------------------

def merkle_root(hash_list):

    hashes = hash_list.copy()

    while len(hashes) > 1:

        if len(hashes)%2==1:

            hashes.append(hashes[-1])

        new=[]

        for i in range(0,len(hashes),2):

            value=hashlib.sha256(

                (hashes[i]+hashes[i+1]).encode()

            ).hexdigest()

            new.append(value)

        hashes=new

    return hashes[0]

# --------------------------------------------------
# Batch Size
# --------------------------------------------------

BATCH_SIZE=20

verified=0

tampered=0

# --------------------------------------------------
# Process Batch
# --------------------------------------------------

batch_number=1

for start in range(0,len(incidents),BATCH_SIZE):

    records=incidents[start:start+BATCH_SIZE]

    hashes=[]

    confidence=0

    for r in records:

        hashes.append(

            sha256(r)

        )

        confidence+=r["fault_probability"]

    avg_confidence=confidence/len(records)

    root=merkle_root(hashes)

    batch_id=f"BATCH{batch_number:03}"

    # -----------------------------
    # Read Blockchain
    # -----------------------------

    blockchain_data = contract.functions.getBatch(batch_number - 1).call()

    batch_id = blockchain_data[0]

    stored_root = blockchain_data[1]

    machine = blockchain_data[3]

    production = blockchain_data[4]

    total_incidents = blockchain_data[5]

    critical = blockchain_data[6]

    risk = blockchain_data[7]

    avg_confidence_chain = blockchain_data[8]

    model_version = blockchain_data[9]

    if root==stored_root:

        status="VERIFIED"

        verified+=1

    else:

        status="TAMPERED"

        tampered+=1

    print()

    print("="*70)

    print(batch_id)

    print("Machine ID          :", machine)

    print("Production Line     :", production)

    print("Risk Level          :", risk)

    print("Total Incidents     :", total_incidents)

    print("Critical Incidents  :", critical)

    print("Average Confidence  :", avg_confidence_chain,"%")

    print("Model Version       :", model_version)

    print()

    print("Stored Merkle Root")

    print(stored_root)

    print()

    print("Computed Merkle Root")

    print(root)

    print()

    print("STATUS :", status)

    print("="*70)

    batch_number+=1

print()

print("="*70)

print("Verified :",verified)

print("Tampered :",tampered)

print("="*70)