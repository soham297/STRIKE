import json
from web3 import Web3

# ------------------------------------------------
# Connect to Ganache
# ------------------------------------------------

ganache = Web3(Web3.HTTPProvider("http://127.0.0.1:8545"))

if not ganache.is_connected():
    print("Cannot connect to Ganache")
    exit()

print("Connected to Ganache")

# ------------------------------------------------
# Load ABI
# ------------------------------------------------

with open(
    "artifacts/contracts/IndustrialAudit.sol/IndustrialAudit.json",
    "r"
) as f:

    artifact = json.load(f)

abi = artifact["abi"]

# ------------------------------------------------
# Contract Address
# ------------------------------------------------

contract_address = Web3.to_checksum_address(
    "0x5901349986534E059845472AFB270b9117668C30"
)

contract = ganache.eth.contract(
    address=contract_address,
    abi=abi
)

# ------------------------------------------------
# Use First Ganache Account
# ------------------------------------------------

account = ganache.eth.accounts[0]

# ------------------------------------------------
# Load Batch Metadata
# ------------------------------------------------

with open("logs/batches.json") as f:
    batches = json.load(f)

# ------------------------------------------------
# Load Merkle Roots
# ------------------------------------------------

with open("logs/merkle_roots.json") as f:
    roots = json.load(f)

print("\nUploading Audit Batches...\n")

# ------------------------------------------------
# Store Every Batch
# ------------------------------------------------

for batch, root in zip(batches, roots):

    tx = contract.functions.storeBatch(

        batch["batch_id"],

        root["merkle_root"],

        batch["timestamp"],

        batch["machine_id"],

        batch["production_line"],

        batch["total_incidents"],

        batch["critical_incidents"],

        batch["risk_level"],

        int(batch["average_confidence"]),

        batch["model_version"]

    ).transact({

        "from": account

    })

    receipt = ganache.eth.wait_for_transaction_receipt(tx)

    print("=" * 60)
    print("Stored :", batch["batch_id"])
    print("Transaction :", receipt.transactionHash.hex())
    print("=" * 60)

print("\nAll Audit Batches Stored Successfully!")