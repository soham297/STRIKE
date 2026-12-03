import hashlib
import json

def generate_hash(record):

    # Convert dictionary to a fixed JSON string
    record_string = json.dumps(record, sort_keys=True)

    # SHA-256 Hash
    return hashlib.sha256(record_string.encode()).hexdigest()