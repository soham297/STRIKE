from web3 import Web3
import json

w3 = Web3(Web3.HTTPProvider("http://172.16.68.214:8545"))

contract_address = "0xD308f2E6620CFE94C54C0d5adc357873D4586271"

with open("build/contract_sol_SensorStorage.abi") as f:
    abi = json.load(f)

contract = w3.eth.contract(address=contract_address, abi=abi)

w3.eth.default_account = w3.eth.accounts[0]

hash_value = input("Enter hash: ")

tx_hash = contract.functions.storeHash(hash_value).transact()
w3.eth.wait_for_transaction_receipt(tx_hash)

print("Hash stored on blockchain!")
