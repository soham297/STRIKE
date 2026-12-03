from web3 import Web3
import json

w3 = Web3(Web3.HTTPProvider("http://172.16.68.190:8545"))

contract_address = "0x87226022C0c75Ead9a4F9e895526D3353036A7a0"

with open("build/contract_sol_SensorStorage.abi") as f:
    abi = json.load(f)

contract = w3.eth.contract(address=contract_address, abi=abi)
print(contract.functions)

stored_hash = contract.functions.getHash().call()

print("Blockchain Hash:", stored_hash)
