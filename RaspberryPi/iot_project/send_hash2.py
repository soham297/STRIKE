from web3 import Web3
import json

w3 = Web3(Web3.HTTPProvider("http://172.16.68.190:8545"))

contract_address = "0x87226022C0c75Ead9a4F9e895526D3353036A7a0"

with open("build/contract_sol_SensorStorage.abi") as f:
    abi = json.load(f)

contract = w3.eth.contract(address=contract_address, abi=abi)

w3.eth.default_account = w3.eth.accounts[0]

def send_to_blockchain(hash_value):
    tx_hash = contract.functions.storeHash(hash_value).transact()
    w3.eth.wait_for_transaction_receipt(tx_hash)
    print("Stored on blockchain:", hash_value)
