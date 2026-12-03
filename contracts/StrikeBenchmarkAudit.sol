// SPDX-License-Identifier: MIT
pragma solidity ^0.8.28;

// Experimental local-chain benchmark, not a production audit contract.
contract StrikeBenchmarkAudit {
    address public immutable owner = msg.sender;
    struct Entry { bytes32 commitment; uint256 count; }
    Entry[] private entries;
    bytes[] private rawRecords;
    event Committed(uint256 indexed index, bytes32 commitment, uint256 count);
    event RawStored(uint256 indexed index, bytes32 digest);
    modifier onlyOwner() { require(msg.sender == owner, "owner only"); _; }
    function storeCommitment(bytes32 commitment, uint256 count) external onlyOwner {
        require(count > 0, "empty batch");
        entries.push(Entry(commitment, count));
        emit Committed(entries.length - 1, commitment, count);
    }
    function storeRaw(bytes calldata record) external onlyOwner {
        rawRecords.push(record);
        emit RawStored(rawRecords.length - 1, sha256(record));
    }
    function getCommitment(uint256 index) external view returns (bytes32, uint256) {
        Entry storage e = entries[index]; return (e.commitment, e.count);
    }
    function getRaw(uint256 index) external view returns (bytes memory) { return rawRecords[index]; }
    function totalCommitments() external view returns (uint256) { return entries.length; }
    function totalRaw() external view returns (uint256) { return rawRecords.length; }
}
