
import json
import hashlib
from pathlib import Path
from datetime import datetime, timezone
from web3 import Web3

ROOT = Path(__file__).resolve().parent.parent

RPC_URL = "http://127.0.0.1:8545"

ARTIFACT = (
    ROOT / "artifacts_e09" / "contracts"
    / "StrikeBenchmarkAudit.sol"
    / "StrikeBenchmarkAudit.json"
)

OUTPUT = (
    ROOT / "research_results"
    / "hardware_integration"
    / "deployment.json"
)

# Connect to the existing blockchain
w3 = Web3(Web3.HTTPProvider(
    RPC_URL,
    request_kwargs={"timeout": 30}
))

assert w3.is_connected(), "Ganache connection failed"
assert w3.eth.chain_id == 1337, "Unexpected chain ID"

assert "ganache" in w3.client_version.lower(), (
    "Expected Ganache development network"
)

genesis = w3.eth.get_block(0)["hash"].hex()

assert genesis.removeprefix("0x") == (
    "412aff869eeb5a59bb6cd21ef7d7c5239"
    "cef942b33e0f5bb4a82f9fdd59c9ed8"
), "Unexpected blockchain genesis hash"

# Avoid accidentally repeating the deployment
if OUTPUT.exists():
    raise SystemExit(
        f"Deployment configuration already exists: {OUTPUT}"
    )

print("STRIKE HARDWARE CONTRACT DEPLOYMENT")
print("-----------------------------------")
print("Connected:", w3.is_connected())
print("Chain ID:", w3.eth.chain_id)
print("Current Block:", w3.eth.block_number)

# Load existing compiled contract
artifact_bytes = ARTIFACT.read_bytes()
artifact = json.loads(artifact_bytes)

assert artifact["contractName"] == "StrikeBenchmarkAudit"

abi = artifact["abi"]
bytecode = artifact["bytecode"]

assert bytecode not in ("", "0x"), "Empty contract bytecode"

artifact_hash = hashlib.sha256(artifact_bytes).hexdigest()

# Use first Ganache development account
account = w3.eth.accounts[0]

print("Deployment Account:", account)

# Prepare contract
factory = w3.eth.contract(
    abi=abi,
    bytecode=bytecode
)

# Deploy dedicated hardware experiment contract
print("\nDeploying hardware test contract...")

tx_hash = factory.constructor().transact({
    "from": account
})

receipt = w3.eth.wait_for_transaction_receipt(
    tx_hash,
    timeout=120
)

assert receipt["status"] == 1, "Deployment failed"

address = receipt["contractAddress"]
code = w3.eth.get_code(address)

assert len(code) > 0, "Contract bytecode missing"

contract = w3.eth.contract(
    address=address,
    abi=abi
)

owner = contract.functions.owner().call()
total = contract.functions.totalCommitments().call()

assert owner.lower() == account.lower(), "Owner mismatch"
assert total == 0, "Expected empty contract"

# Record deployment metadata
deployment = {
    "experiment": "STRIKE hardware integration",
    "contract_name": "StrikeBenchmarkAudit",
    "contract_address": address,
    "chain_id": w3.eth.chain_id,
    "genesis_hash": genesis,
    "deployment_account": account,
    "owner": owner,
    "transaction_hash": tx_hash.hex(),
    "deployment_block": receipt["blockNumber"],
    "deployment_gas": receipt["gasUsed"],
    "bytecode_size": len(code),
    "runtime_bytecode_sha256": hashlib.sha256(
        bytes(code)
    ).hexdigest(),
    "artifact_sha256": artifact_hash,
    "initial_commitments": total,
    "timestamp_utc": datetime.now(
        timezone.utc
    ).isoformat(),
    "abi": abi
}

OUTPUT.parent.mkdir(parents=True, exist_ok=True)

OUTPUT.write_text(
    json.dumps(deployment, indent=4),
    encoding="utf-8"
)

print("\nDEPLOYMENT SUCCESSFUL")
print("---------------------")
print("Contract Address:", address)
print("Transaction Hash:", tx_hash.hex())
print("Deployment Block:", receipt["blockNumber"])
print("Gas Used:", receipt["gasUsed"])
print("Bytecode Size:", len(code))
print("Contract Owner:", owner)
print("Initial Commitments:", total)
print("\nConfiguration saved:", OUTPUT)
