
"""
STRIKE E11-B
Physical Raspberry Pi cryptographic commitment
and remote blockchain transaction experiment.
"""

import argparse
import json
import hashlib
import platform
import time
import uuid

from pathlib import Path
from datetime import datetime, timezone
from web3 import Web3

ROOT = Path(__file__).resolve().parent.parent

BASE = ROOT / "research_results" / "hardware_integration"

DEPLOYMENT = BASE / "deployment.json"


def sha256(data):
    return hashlib.sha256(data).digest()


def encode(record):
    return json.dumps(
        record,
        sort_keys=True,
        allow_nan=False
    ).encode("utf-8")


def merkle_commitment(encoded_records):

    if not encoded_records:
        raise ValueError("Empty record collection")

    # Domain-separated leaf hashes
    leaves = [
        sha256(b"\x00" + record)
        for record in encoded_records
    ]

    level = leaves.copy()

    # Domain-separated internal nodes
    while len(level) > 1:

        if len(level) % 2:
            level.append(level[-1])

        level = [
            sha256(b"\x01" + level[i] + level[i + 1])
            for i in range(0, len(level), 2)
        ]

    root = level[0]

    # Bind the original record count to the Merkle root
    commitment = sha256(
        b"\x02"
        + len(encoded_records).to_bytes(8, "big")
        + root
    )

    return leaves, root, commitment


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--rpc-url",
        required=True
    )

    parser.add_argument(
        "--records",
        type=int,
        default=5
    )

    args = parser.parse_args()

    if not 1 <= args.records <= 100:
        parser.error("Records must be between 1 and 100")

    config = json.loads(
        DEPLOYMENT.read_text(encoding="utf-8")
    )

    w3 = Web3(Web3.HTTPProvider(
        args.rpc_url,
        request_kwargs={"timeout": 30}
    ))

    print("STRIKE E11-B HARDWARE EXPERIMENT")
    print("--------------------------------")

    # Verify blockchain identity
    assert w3.is_connected(), "RPC connection failed"

    assert w3.eth.chain_id == config["chain_id"], (
        "Chain ID mismatch"
    )

    assert "ganache" in w3.client_version.lower(), (
        "Expected Ganache development blockchain"
    )

    genesis = w3.eth.get_block(0)["hash"].hex()

    assert genesis.removeprefix("0x") == (
        config["genesis_hash"].removeprefix("0x")
    ), "Genesis hash mismatch"

    address = Web3.to_checksum_address(
        config["contract_address"]
    )

    code = w3.eth.get_code(address)

    assert len(code) > 0, "Contract not deployed"

    runtime_hash = hashlib.sha256(
        bytes(code)
    ).hexdigest()

    assert runtime_hash == (
        config["runtime_bytecode_sha256"]
    ), "Contract bytecode fingerprint mismatch"

    contract = w3.eth.contract(
        address=address,
        abi=config["abi"]
    )

    owner = contract.functions.owner().call()

    assert owner.lower() == config["owner"].lower(), (
        "Contract owner mismatch"
    )

    assert owner.lower() in [
        account.lower()
        for account in w3.eth.accounts
    ], "Owner account unavailable"

    initial_count = (
        contract.functions.totalCommitments().call()
    )

    # This test must use the fresh dedicated contract.
    if initial_count != 0:
        raise SystemExit(
            "Contract is not empty. "
            "Inspect the previous experiment before rerunning."
        )

    print("Connected:", True)
    print("Chain ID:", w3.eth.chain_id)
    print("Contract:", address)
    print("Bytecode verification: PASSED")
    print("Initial commitments:", initial_count)

    run_id = uuid.uuid4().hex[:12]

    timestamp = datetime.now(
        timezone.utc
    ).isoformat()

    output = BASE / f"pi_commit_{run_id}"

    output.mkdir(parents=True, exist_ok=False)

    # Controlled synthetic records, not sensor readings
    records = []

    for i in range(args.records):

        records.append({
            "incident_id": f"E11B-{run_id}-{i:04d}",
            "timestamp": timestamp,
            "machine_id": "TEST-M01",
            "production_line": "TEST-L01",
            "temperature": 75.0 + i,
            "vibration": 1.1 + i * 0.01,
            "acoustic": 0.8 + i * 0.01,
            "current": 14.0 + i * 0.1,
            "status": "TEST_INCIDENT",
            "source": "controlled_synthetic"
        })

    # Save source records before submitting any transaction
    (output / "records.json").write_text(
        json.dumps(records, indent=4),
        encoding="utf-8"
    )

    # Measure serialization
    t0 = time.perf_counter_ns()

    encoded = [encode(record) for record in records]

    t1 = time.perf_counter_ns()

    serialization_us = (t1 - t0) / 1000

    # Measure SHA-256 and Merkle commitment
    t0 = time.perf_counter_ns()

    leaves, root, commitment = merkle_commitment(encoded)

    t1 = time.perf_counter_ns()

    commitment_us = (t1 - t0) / 1000

    commitment_data = {
        "record_count": len(records),
        "leaf_hashes": [leaf.hex() for leaf in leaves],
        "merkle_root": root.hex(),
        "commitment": commitment.hex(),
        "algorithm": "SHA256 domain-separated count-bound",
        "serialized_bytes": sum(map(len, encoded))
    }

    (output / "commitment.json").write_text(
        json.dumps(commitment_data, indent=4),
        encoding="utf-8"
    )

    print("\nIncident records:", len(records))
    print("Merkle root:", root.hex())
    print("Final commitment:", commitment.hex())

    print(
        "Serialization latency (us):",
        round(serialization_us, 3)
    )

    print(
        "Commitment latency (us):",
        round(commitment_us, 3)
    )

    # Submit actual blockchain transaction
    print("\nSubmitting blockchain transaction...")

    t0 = time.perf_counter_ns()

    tx = contract.functions.storeCommitment(
        commitment,
        len(records)
    ).transact({"from": owner})

    t1 = time.perf_counter_ns()

    submission_ms = (t1 - t0) / 1e6

    # Save transaction hash immediately
    (output / "transaction_pending.json").write_text(
        json.dumps({
            "transaction_hash": tx.hex(),
            "contract_address": address
        }, indent=4),
        encoding="utf-8"
    )

    receipt = w3.eth.wait_for_transaction_receipt(
        tx,
        timeout=120,
        poll_latency=0.05
    )

    t2 = time.perf_counter_ns()

    receipt_wait_ms = (t2 - t1) / 1e6

    total_receipt_ms = (t2 - t0) / 1e6

    assert receipt["status"] == 1, (
        "Transaction execution failed"
    )

    # Remote readback verification
    t0 = time.perf_counter_ns()

    stored_root, stored_count = (
        contract.functions.getCommitment(
            initial_count
        ).call()
    )

    t1 = time.perf_counter_ns()

    readback_ms = (t1 - t0) / 1e6

    final_count = (
        contract.functions.totalCommitments().call()
    )

    integrity_ok = (
        bytes(stored_root) == commitment
        and stored_count == len(records)
        and final_count == initial_count + 1
    )

    # Actual experimental results
    results = {
        "experiment": "E11-B",
        "run_id": run_id,
        "device": "Raspberry Pi 3 Model B",
        "platform": platform.platform(),
        "python": platform.python_version(),
        "timestamp_utc": timestamp,
        "record_source": "controlled_synthetic",
        "rpc_url": args.rpc_url,
        "chain_id": w3.eth.chain_id,
        "genesis_hash": genesis,
        "contract_address": address,
        "runtime_bytecode_sha256": runtime_hash,
        "record_count": len(records),
        "commitment_index": initial_count,
        "commitment": commitment.hex(),
        "stored_commitment": bytes(stored_root).hex(),
        "stored_record_count": stored_count,
        "transaction_hash": tx.hex(),
        "block_number": receipt["blockNumber"],
        "transaction_status": receipt["status"],
        "gas_used": receipt["gasUsed"],
        "serialization_us": serialization_us,
        "commitment_us": commitment_us,
        "submission_ms": submission_ms,
        "receipt_wait_ms": receipt_wait_ms,
        "total_receipt_ms": total_receipt_ms,
        "readback_ms": readback_ms,
        "measured_stage_sum_ms": (
            serialization_us / 1000
            + commitment_us / 1000
            + total_receipt_ms
            + readback_ms
        ),
        "initial_commitments": initial_count,
        "final_commitments": final_count,
        "integrity_verified": integrity_ok
    }

    (output / "results.json").write_text(
        json.dumps(results, indent=4),
        encoding="utf-8"
    )

    print("\nEXPERIMENT RESULTS")
    print("------------------")

    for key, value in results.items():
        print(f"{key}: {value}")

    print("\nResults saved:", output)

    if not integrity_ok:
        raise RuntimeError("Integrity verification failed")

    print("\nSTRIKE E11-B: PASSED")


if __name__ == "__main__":
    main()
