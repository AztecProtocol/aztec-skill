// B6 on a local network: two members, each with its own PXE that holds the group's keys
// (group = test account 2, registered in both wallets), send spends at the same time, so both
// are built against the same chain tip. spend_mine (member-selected inputs): both should land.
// Control, spend_any (largest note of the group): both pick the same note, so one should fail.
// Each round runs twice. Members: a = test account 0 (wallet A), b = test account 1 (wallet B).
import { Contract } from '@aztec-labs/aztec.js/contracts';
import { extraWallet, load, attempt, report, CHECK_DIR } from './common.mjs';
import { createAztecNodeClient, waitForNode } from '@aztec-labs/aztec.js/node';

const art = load(`${CHECK_DIR}/target/group_purse-GroupPurse.json`);
const node = createAztecNodeClient(process.env.AZTEC_NODE_URL ?? 'http://localhost:8080');
await waitForNode(node);
const { wallet: wA, accounts: [a, gA] } = await extraWallet(node, [0, 2]);
const { wallet: wB, accounts: [b, gB] } = await extraWallet(node, [1, 2]);
const g = gA;
const deployed = await Contract.deploy(wA, art, []).send({ from: a, skipInitialization: true });
const pA = deployed.contract;
const instance = (await wA.getContractMetadata(pA.address)).instance;
await wB.registerContract(instance, art);
const pB = await Contract.at(pA.address, art, wB);
await wA.registerSender(b, 'b');
await wB.registerSender(a, 'a');
const out = { contract: String(pA.address), sameGroupAddress: String(gA) === String(gB), deposits: [], rounds: {} };
for (const [m, v] of [[a, 100n], [a, 90n], [b, 80n], [b, 70n]]) {
  out.deposits.push(await attempt(async () => (await pA.methods.deposit(g, m, v).send({ from: a })).receipt.status));
}
const bal = async () => ({
  aSeenByA: (await pA.methods.sub_balance(g, a).simulate({ from: a, additionalScopes: [g] })).result,
  bSeenByA: (await pA.methods.sub_balance(g, b).simulate({ from: a, additionalScopes: [g] })).result,
  aSeenByB: (await pB.methods.sub_balance(g, a).simulate({ from: b, additionalScopes: [g] })).result,
  bSeenByB: (await pB.methods.sub_balance(g, b).simulate({ from: b, additionalScopes: [g] })).result,
});
out.balancesStart = await bal();
const pair = async (fn, va, vb) => {
  const blockBefore = await node.getBlockNumber();
  const [ra, rb] = await Promise.all([
    attempt(async () => (await pA.methods[fn](g, va).send({ from: a, additionalScopes: [g] })).receipt.status),
    attempt(async () => (await pB.methods[fn](g, vb).send({ from: b, additionalScopes: [g] })).receipt.status),
  ]);
  return { blockBefore, a: ra, b: rb, blockAfter: await node.getBlockNumber() };
};
out.rounds.mine1 = await pair('spend_mine', 1n, 2n);
out.rounds.mine2 = await pair('spend_mine', 3n, 4n);
out.balancesAfterMine = await bal();
out.rounds.anyControl1 = await pair('spend_any', 1n, 1n);
out.rounds.anyControl2 = await pair('spend_any', 1n, 1n);
out.balancesEnd = await bal();
report(out);
process.exit(0);
