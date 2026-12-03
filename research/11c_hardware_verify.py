
"""
STRIKE E11-C
Independent Windows forensic verification
of Raspberry Pi-generated blockchain commitments.
Read-only blockchain operations.
"""

import argparse
import copy
import csv
import hashlib
import json
import platform
import time

from pathlib import Path
from datetime import datetime, timezone
from web3 import Web3

ROOT = Path(__file__).resolve().parent.parent

BASE = ROOT / "research_results" / "hardware_integration"

RPC_URL = "http://127.0.0.1:8545"


def sha256(data):
    return hashlib.sha256(data).digest()


def compute_commitment(records):

    if not records:
        raise ValueError("Empty incident collection")

    # Independent implementation:
    # Serialize each record and calculate its leaf hash.
    level = []

    for record in records:

        payload = json.dumps(
            record,
            sort_keys=True,
            allow_nan=False
        ).encode("utf-8")

        leaf = sha256(bytes([0]) + payload)

        level.append(leaf)

    # Construct the Merkle tree.
    while len(level) > 1:

        parents = []

        for i in range(0, len(level), 2):

            left = level[i]

            right = level[
                min(i + 1, len(level) - 1)
            ]

            parent = sha256(
                bytes([1]) + left + right
            )

            parents.append(parent)

        level = parents

    root = level[0]

    commitment = sha256(
        bytes([2])
        + len(records).to_bytes(8, "big")
        + root
    )

    return root, commitment


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--run-id",
        required=True
    )

    args = parser.parse_args()

    source = BASE / f"pi_commit_{args.run_id}"

    config = json.loads(
        (BASE / "deployment.json").read_text(
            encoding="utf-8"
        )
    )

    records = json.loads(
        (source / "records.json").read_text(
            encoding="utf-8"
        )
    )

    pi_results = json.loads(
        (source / "results.json").read_text(
            encoding="utf-8"
        )
    )

    w3 = Web3(Web3.HTTPProvider(
        RPC_URL,
        request_kwargs={"timeout": 30}
    ))

    assert w3.is_connected(), "RPC connection failed"

    assert w3.eth.chain_id == config["chain_id"], (
        "Chain ID mismatch"
    )

    genesis = w3.eth.get_block(0)["hash"].hex()

    assert genesis.removeprefix("0x") == (
        config["genesis_hash"].removeprefix("0x")
    ), "Genesis mismatch"

    address = Web3.to_checksum_address(
        config["contract_address"]
    )

    code = w3.eth.get_code(address)

    assert hashlib.sha256(bytes(code)).hexdigest() == (
        config["runtime_bytecode_sha256"]
    ), "Contract bytecode mismatch"

    contract = w3.eth.contract(
        address=address,
        abi=config["abi"]
    )

    print("STRIKE E11-C FORENSIC VERIFICATION")
    print("-----------------------------------")
    print("Connected:", True)
    print("Chain ID:", w3.eth.chain_id)
    print("Contract:", address)
    print("Source run:", args.run_id)

    # Independently verify the actual transaction receipt.
    tx_hash = pi_results["transaction_hash"]

    receipt = w3.eth.get_transaction_receipt(
        Web3.to_bytes(hexstr=tx_hash)
    )

    assert receipt["status"] == 1, (
        "Original transaction failed"
    )

    assert receipt["to"].lower() == address.lower(), (
        "Transaction destination mismatch"
    )

    assert receipt["blockNumber"] == (
        pi_results["block_number"]
    ), "Transaction block mismatch"

    assert receipt["gasUsed"] == (
        pi_results["gas_used"]
    ), "Gas consumption mismatch"

    events = contract.events.Committed().process_receipt(
        receipt
    )

    assert len(events) == 1, "Unexpected commitment events"

    event = events[0]["args"]

    index = int(event["index"])

    assert index == pi_results["commitment_index"]

    # Retrieve the authoritative on-chain commitment.
    stored_root, stored_count = (
        contract.functions.getCommitment(index).call()
    )

    onchain_commitment = bytes(stored_root)

    assert bytes(event["commitment"]) == onchain_commitment

    assert int(event["count"]) == stored_count

    print("Transaction receipt verification: PASSED")
    print("On-chain commitment:", onchain_commitment.hex())
    print("On-chain record count:", stored_count)

    # Prepare controlled tampering scenarios.
    modified = copy.deepcopy(records)
    modified[2]["temperature"] += 10.0

    deleted = copy.deepcopy(records)
    del deleted[2]

    inserted = copy.deepcopy(records)
    fake_record = copy.deepcopy(records[0])
    fake_record["incident_id"] = "UNAUTHORIZED-INSERT"
    inserted.insert(2, fake_record)

    reordered = copy.deepcopy(records)
    reordered[0], reordered[1] = (
        reordered[1], reordered[0]
    )

    duplicated = copy.deepcopy(records)
    duplicated.append(copy.deepcopy(records[-1]))

    scenarios = [
        ("original", records, True),
        ("modification", modified, False),
        ("deletion", deleted, False),
        ("insertion", inserted, False),
        ("reordering", reordered, False),
        ("duplication", duplicated, False)
    ]

    original_root, original_commitment = (
        compute_commitment(records)
    )

    print("\nIndependent original commitment:")
    print(original_commitment.hex())

    results = []

    print("\nTAMPERING DETECTION TESTS")
    print("-------------------------")

    for name, candidate, expected in scenarios:

        start = time.perf_counter_ns()

        root, commitment = compute_commitment(
            candidate
        )

        hash_match = (
            commitment == onchain_commitment
        )

        count_match = (
            len(candidate) == stored_count
        )

        accepted = hash_match and count_match

        latency_us = (
            time.perf_counter_ns() - start
        ) / 1000

        correct = accepted == expected

        row = {
            "scenario": name,
            "record_count": len(candidate),
            "merkle_root": root.hex(),
            "commitment": commitment.hex(),
            "merkle_root_matches_original": (
                root == original_root
            ),
            "commitment_matches_chain": hash_match,
            "record_count_matches_chain": count_match,
            "expected_accepted": expected,
            "actual_accepted": accepted,
            "test_passed": correct,
            "verification_us": latency_us
        }

        results.append(row)

        print(
            f"{name:15s} | "
            f"{'ACCEPTED' if accepted else 'REJECTED':8s} | "
            f"{'PASS' if correct else 'FAIL'} | "
            f"{latency_us:.3f} us"
        )

    tampered = results[1:]

    detected = sum(
        not row["actual_accepted"]
        for row in tampered
    )

    passed = sum(
        row["test_passed"]
        for row in results
    )

    duplication_test = results[-1]

    summary = {
        "experiment": "E11-C",
        "source_run_id": args.run_id,
        "platform": platform.platform(),
        "python": platform.python_version(),
        "timestamp_utc": datetime.now(
            timezone.utc
        ).isoformat(),
        "chain_id": w3.eth.chain_id,
        "genesis_hash": genesis,
        "contract_address": address,
        "transaction_hash": tx_hash,
        "transaction_block": receipt["blockNumber"],
        "transaction_gas": receipt["gasUsed"],
        "onchain_commitment": onchain_commitment.hex(),
        "independent_commitment": (
            original_commitment.hex()
        ),
        "original_record_count": len(records),
        "stored_record_count": stored_count,
        "original_verified": (
            results[0]["actual_accepted"]
        ),
        "tampering_scenarios": len(tampered),
        "tampering_detected": detected,
        "scenario_detection_percent": (
            100 * detected / len(tampered)
        ),
        "total_tests": len(results),
        "passed_tests": passed,
        "duplicate_last_root_collision": (
            duplication_test[
                "merkle_root_matches_original"
            ]
        ),
        "count_bound_rejects_duplication": (
            not duplication_test[
                "commitment_matches_chain"
            ]
        ),
        "all_tests_passed": (
            passed == len(results)
        )
    }

    output = BASE / (
        f"windows_verify_{args.run_id}_"
        f"{datetime.now():%Y%m%d_%H%M%S_%f}"
    )

    output.mkdir(
        parents=True,
        exist_ok=False
    )

    with (output / "tampering_results.csv").open(
        "w",
        newline="",
        encoding="utf-8"
    ) as f:

        writer = csv.DictWriter(
            f,
            fieldnames=list(results[0])
        )

        writer.writeheader()
        writer.writerows(results)

    (output / "verification_summary.json").write_text(
        json.dumps(summary, indent=4),
        encoding="utf-8"
    )

    print("\nFINAL VERIFICATION SUMMARY")
    print("--------------------------")

    for key, value in summary.items():
        print(f"{key}: {value}")

    print("\nResults saved:", output)

    if not summary["all_tests_passed"]:
        raise SystemExit("STRIKE E11-C: FAILED")

    print("\nSTRIKE E11-C: PASSED")


if __name__ == "__main__":
    main()
