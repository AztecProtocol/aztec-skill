// B22: a withdrawal (L2-to-L1 message) on the local network, waited to PROVEN with no time warp, then
// consumed from the L1 Outbox by a portal.
// Question: does the local network settle the transaction's epoch (or a partial-epoch root) without
// a warp, and can the message be consumed before its epoch is complete?
// Controls that must fail: consuming the same message twice; consuming with a different content.
import { readFileSync } from 'node:fs';
import { Contract } from '@aztec-labs/aztec.js/contracts';
import { Fr } from '@aztec-labs/aztec.js/fields';
import { EthAddress } from '@aztec-labs/aztec.js/addresses';
import { TxStatus } from '@aztec-labs/stdlib/tx';
import { computeL2ToL1MessageHash } from '@aztec-labs/stdlib/hash';
import { computeL2ToL1MembershipWitness } from '@aztec-labs/stdlib/messaging';
import { OutboxAbi } from '@aztec-foundation/l1-artifacts/OutboxAbi';
import { createWalletClient, createPublicClient, http } from 'viem';
import { mnemonicToAccount } from 'viem/accounts';
import { foundry } from 'viem/chains';
import { setup, load, attempt, report, nodeRpc, CHECK_DIR } from './common.mjs';
import { freshAccount } from './mine.mjs';

const probeArt = load(`${CHECK_DIR}/contract/target/exit_probe-ExitProbe.json`);
const portalJ = JSON.parse(readFileSync(`${CHECK_DIR}/l1/out/ExitPortal.sol/ExitPortal.json`, 'utf8'));
const { node, wallet } = await setup(0);
const me = await freshAccount(wallet);
const out = { cases: {} };
const rpcUrl = process.env.L1_RPC_URL ?? 'http://127.0.0.1:8545';
const l1 = createWalletClient({ account: mnemonicToAccount('test test test test test test test test test test test junk', { addressIndex: 8 }), chain: foundry, transport: http(rpcUrl) });
const pub = createPublicClient({ chain: foundry, transport: http(rpcUrl) });
const { l1ContractAddresses: { outboxAddress }, rollupVersion, l1ChainId } = await node.getNodeInfo();

const portal = (await pub.waitForTransactionReceipt({ hash: await l1.deployContract({ abi: portalJ.abi, bytecode: portalJ.bytecode.object, args: [outboxAddress.toString(), BigInt(rollupVersion)] }) })).contractAddress;
const { contract: probe } = await Contract.deploy(wallet, probeArt, []).send({ from: me.from, fee: me.fee });
await pub.waitForTransactionReceipt({ hash: await l1.writeContract({ address: portal, abi: portalJ.abi, functionName: 'setL2Sender', args: [probe.address.toString()] }) });

const tips = async () => ({ latest: await nodeRpc('node_getBlockNumber', []), checkpointed: await nodeRpc('node_getBlockNumber', ['checkpointed']).catch(() => 'n/a'), proven: await nodeRpc('node_getBlockNumber', ['proven']) });
const content = Fr.random();
out.tipsBefore = await tips();
const t0 = Date.now();
const sent = await attempt(async () => (await probe.methods.exit(EthAddress.fromString(portal), content).send({ from: me.from, fee: me.fee, wait: { waitForStatus: TxStatus.PROVEN, timeout: 600 } })).receipt);
out.cases['1_exit_wait_proven_no_warp'] = sent.ok ? { status: sent.value.status, blockNumber: sent.value.blockNumber, epochNumber: sent.value.epochNumber, secondsToProven: (Date.now() - t0) / 1000 } : sent;
out.tipsAfter = await tips();
if (sent.ok) {
  const r = sent.value;
  const cps = await node.getCheckpointsData({ epoch: r.epochNumber });
  const block = await node.getBlock(r.blockNumber);
  out.epoch = { epoch: r.epochNumber, checkpointsInEpochSoFar: cps.length, txCheckpoint: block.checkpointNumber, epochCheckpoints: cps.map(c => c.checkpointNumber) };
  const msgHash = computeL2ToL1MessageHash({ l2Sender: probe.address, l1Recipient: EthAddress.fromString(portal), content, rollupVersion: new Fr(rollupVersion), chainId: new Fr(l1ChainId) });
  const reader = { getRoots: async epoch => (await pub.readContract({ address: outboxAddress.toString(), abi: OutboxAbi, functionName: 'getRoots', args: [BigInt(epoch)] })).map(x => Fr.fromString(x)) };
  const w = await computeL2ToL1MembershipWitness(node, reader, msgHash, r.txHash);
  out.witness = w ? { epochNumber: w.epochNumber, numCheckpointsInEpoch: w.numCheckpointsInEpoch, leafIndex: w.leafIndex, pathLength: w.siblingPath.toFields().length } : 'none';
  const withdraw = c => attempt(async () => {
    const hash = await l1.writeContract({ address: portal, abi: portalJ.abi, functionName: 'withdraw', args: [c.toString(), BigInt(w.epochNumber), BigInt(w.numCheckpointsInEpoch), w.leafIndex, w.siblingPath.toFields().map(f => f.toString())] });
    return (await pub.waitForTransactionReceipt({ hash })).status;
  });
  if (w) {
    out.cases['c1_control_wrong_content'] = await withdraw(Fr.random());
    out.cases['2_consume_on_L1'] = await withdraw(content);
    out.cases['c2_control_consume_twice'] = await withdraw(content);
    out.portalConsumedCount = String(await pub.readContract({ address: portal, abi: portalJ.abi, functionName: 'consumed' }));
  }
}
report(out);
process.exit(0);
