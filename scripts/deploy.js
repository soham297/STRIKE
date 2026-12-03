const { ethers } = require("hardhat");

async function main() {

    console.log("Deploying IndustrialAudit...");

    const Factory = await ethers.getContractFactory("IndustrialAudit");

    const contract = await Factory.deploy();

    await contract.deployed();

    console.log("--------------------------------");
    console.log("Contract deployed successfully");
    console.log("Address:", contract.address);
    console.log("--------------------------------");
}

main()
    .then(() => process.exit(0))
    .catch((error) => {
        console.error(error);
        process.exit(1);
    });