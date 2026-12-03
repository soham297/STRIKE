
 // Separate benchmark build; does not overwrite the original Hardhat artifacts.
require('@nomiclabs/hardhat-ethers');

module.exports = {
    solidity: {
        version: '0.8.28',
        settings: {
            optimizer: {
                enabled: true,
                runs: 200
            },
            viaIR: true,
            evmVersion: 'shanghai'
        }
    },
    paths: {
        sources: './contracts',
        artifacts: './artifacts_e09',
        cache: './cache_e09'
    },
    networks: {
        ganache: {
            url: 'http://127.0.0.1:8545'
        }
    }
};
