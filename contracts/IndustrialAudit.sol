// SPDX-License-Identifier: MIT

pragma solidity ^0.8.28;

contract IndustrialAudit {

    struct AuditBatch {

        string batchId;

        string merkleRoot;

        string timestamp;

        string machineId;

        string productionLine;

        uint256 totalIncidents;

        uint256 criticalIncidents;

        string riskLevel;

        uint256 averageConfidence;

        string modelVersion;

    }

    AuditBatch[] public auditBatches;

    event BatchStored(

        string batchId,

        string merkleRoot,

        string riskLevel,

        uint256 totalIncidents

    );

    function storeBatch(

        string memory batchId,

        string memory merkleRoot,

        string memory timestamp,

        string memory machineId,

        string memory productionLine,

        uint256 totalIncidents,

        uint256 criticalIncidents,

        string memory riskLevel,

        uint256 averageConfidence,

        string memory modelVersion

    ) public {

        auditBatches.push(

            AuditBatch(

                batchId,

                merkleRoot,

                timestamp,

                machineId,

                productionLine,

                totalIncidents,

                criticalIncidents,

                riskLevel,

                averageConfidence,

                modelVersion

            )

        );

        emit BatchStored(

            batchId,

            merkleRoot,

            riskLevel,

            totalIncidents

        );

    }

    function getBatch(uint index)

        public

        view

        returns(

            string memory,

            string memory,

            string memory,

            string memory,

            string memory,

            uint256,

            uint256,

            string memory,

            uint256,

            string memory

        )

    {

        AuditBatch memory b = auditBatches[index];

        return(

            b.batchId,

            b.merkleRoot,

            b.timestamp,

            b.machineId,

            b.productionLine,

            b.totalIncidents,

            b.criticalIncidents,

            b.riskLevel,

            b.averageConfidence,

            b.modelVersion

        );

    }

    function totalBatches()

        public

        view

        returns(uint)

    {

        return auditBatches.length;

    }

}