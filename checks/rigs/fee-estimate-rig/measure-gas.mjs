// measure-gas.mjs: measure the mana (L2 gas) and DA gas of deploying and calling tiny public-only
// "forwarder" contracts on an Aztec v6 local network, and write the results as JSON.
//
// For an AI reader: this is the "measure, don't estimate" half of the fee estimate. The other
// half, skills/aztec-v6/scripts/fee_estimate.py, turns gas into Fee Juice and US dollars with live
// mainnet prices. Gas used is
// a property of the transaction shape, not of the network, so gas measured on a local network
// applies to mainnet; the fee per mana does not, so never read prices from a local network.
//
// What it measures (each case is simulated with includeMetadata, then sent, and the receipt's fee
// is divided by the block's fee per L2 gas to cross-check the simulated billed gas):
//   a. Token.transfer_in_public from a Schnorr (initializerless test) account
//   b. first ForwarderSmall deploy: class publication + instance publication + public initializer
//   c. a second ForwarderSmall instance of the already-published class
//   d. a third instance deployed and called (forward) in one BatchCall
//   e. ForwarderSmall.forward on an existing instance (the steady-state call)
//   f-h. the same for ForwarderBig (two immutables, forward + refund) to show the code-size effect
//
// Run: checks/rigs/fee-estimate-rig/run-measure.sh (starts nothing; needs `aztec start --local-network`
// already listening on AZTEC_NODE_URL, default http://localhost:8080). Output: stdout JSON.
import { readFileSync } from 'node:fs';
import { createAztecNodeClient, waitForNode } from '@aztec-labs/aztec.js/node';
import { EmbeddedWallet } from '@aztec-labs/wallets/embedded';
import { getInitialTestAccountsData } from '@aztec-labs/accounts/testing';
import { TokenContract } from '@aztec-labs/noir-contracts.js/Token';
import { Contract, BatchCall, getContractClassFromArtifact } from '@aztec-labs/aztec.js/contracts';
import { loadContractArtifact } from '@aztec-labs/aztec.js/abi';
import { Fr } from '@aztec-labs/aztec.js/fields';

const here = new URL('.', import.meta.url).pathname;
const ART_DIR = process.env.FWD_ART_DIR ?? `${here}contracts`;
const load = p => loadContractArtifact(JSON.parse(readFileSync(p, 'utf8')));
const small = load(`${ART_DIR}/forwarder_small/target/forwarder_small-ForwarderSmall.json`);
const big = load(`${ART_DIR}/forwarder_big/target/forwarder_big-ForwarderBig.json`);

const node = createAztecNodeClient(process.env.AZTEC_NODE_URL ?? 'http://localhost:8080');
await waitForNode(node);
const wallet = await EmbeddedWallet.create(node, { ephemeral: true });
const accts = await getInitialTestAccountsData();
const [alice, bob] = await Promise.all(
  accts.slice(0, 2).map(async a => (await wallet.createSchnorrInitializerlessAccount(a.secret, a.salt, a.signingKey)).address),
);

const g = gas => ({ l2Gas: gas.l2Gas, daGas: gas.daGas });
const results = { nodeInfo: { version: (await node.getNodeInfo()).nodeVersion }, classes: {}, cases: [] };

for (const [name, art] of [['ForwarderSmall', small], ['ForwarderBig', big]]) {
  const cls = await getContractClassFromArtifact(art);
  results.classes[name] = {
    packedBytecodeBytes: cls.packedBytecode.length,
    // the class log carries the bytecode as fields of 31 bytes (bufferAsFields), plus a length prefix
    packedBytecodeFields31: Math.ceil(cls.packedBytecode.length / 31),
  };
}

// Simulate (for gasUsed) then send (for the real fee), and cross-check: mana = fee / feePerL2Gas.
async function measure(label, interaction) {
  const sim = await interaction.simulate({ from: alice, includeMetadata: true });
  const sent = await interaction.send({ from: alice });
  const receipt = sent.receipt;
  const block = await node.getBlock(receipt.blockNumber);
  const fees = block.header.globalVariables.gasFees;
  const row = {
    label,
    simulated: {
      totalGas: g(sim.gasUsed.totalGas),
      billedGas: g(sim.gasUsed.billedGas),
      publicGas: g(sim.gasUsed.publicGas),
      teardownGas: g(sim.gasUsed.teardownGas),
    },
    sent: {
      status: receipt.status,
      transactionFee: receipt.transactionFee.toString(),
      blockFeePerL2Gas: fees.feePerL2Gas.toString(),
      blockFeePerDaGas: fees.feePerDaGas.toString(),
      // DA fee is 0 on v6 networks, so the whole fee is mana times the block's fee per L2 gas
      impliedMana: fees.feePerL2Gas > 0n ? (receipt.transactionFee / fees.feePerL2Gas).toString() : null,
    },
  };
  results.cases.push(row);
  console.error(label, JSON.stringify(row.simulated.billedGas), 'implied mana', row.sent.impliedMana);
  return sent;
}

// Setup: a Token with a public balance for alice and for the forwarders.
const { contract: token } = await TokenContract.deploy(wallet, alice, 'Test', 'TST', 18).send({ from: alice });
await token.methods.mint_to_public(alice, 1_000_000n).send({ from: alice });

// a. plain public transfer from a Schnorr account
await measure('a: Token.transfer_in_public (Schnorr account, public only)', token.methods.transfer_in_public(alice, bob, 1n, 0n));
// a2. a second one, to see that repeat calls cost the same
await measure('a2: Token.transfer_in_public again', token.methods.transfer_in_public(alice, bob, 1n, 0n));

async function forwarderRun(name, art, ctorArgs, forwardArgs) {
  const deploy = salt => Contract.deploy(wallet, art, ctorArgs(), 'constructor', { salt: new Fr(salt), deployer: alice });
  // b. first instance: class + instance + public initializer
  const d1 = deploy(1n);
  const { contract: f1 } = await measure(`b: ${name} first deploy (class + instance + public init)`, d1);
  // c. second instance of the published class
  await measure(`c: ${name} second instance (class already published)`, deploy(2n));
  // e. forward on an existing instance (fund it first)
  await token.methods.mint_to_public(f1.address, 1_000n).send({ from: alice });
  await measure(`e: ${name}.forward on an existing instance`, f1.methods.forward(...forwardArgs()));
  await measure(`e2: ${name}.forward again`, f1.methods.forward(...forwardArgs()));
  // d. deploy a third instance and forward in one BatchCall (fund its address before it exists)
  const d3 = deploy(3n);
  const f3 = await d3.register();
  await token.methods.mint_to_public(f3.address, 1_000n).send({ from: alice });
  await measure(`d: ${name} deploy + first forward in one BatchCall`, new BatchCall(wallet, [d3, f3.methods.forward(...forwardArgs())]));
  return f1;
}

await forwarderRun('ForwarderSmall', small, () => [alice], () => [token.address, bob, 1n]);
const fb = await forwarderRun('ForwarderBig', big, () => [alice, token.address], () => [bob, 1n]);
await measure('e3: ForwarderBig.refund on an existing instance', fb.methods.refund(alice, 1n));

console.log(JSON.stringify(results, (k, v) => (typeof v === 'bigint' ? v.toString() : v), 2));
process.exit(0);
