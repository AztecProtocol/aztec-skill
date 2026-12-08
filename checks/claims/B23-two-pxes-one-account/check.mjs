// B23: two PXEs (two EmbeddedWallets) holding one account A (same secret, salt and signing key).
// 1. A receives a private mint; both PXEs read A's balance.
// 2. PXE1 sends; both read again (does PXE2 find PXE1's change note?).
// 3. PXE2 sends after PXE1's transaction landed (sequential).
// 4. Both prove a transfer before either lands, then both are submitted (concurrent): expect one rejected.
// 1b. PXE2 registers the minter as a sender and reads again.
// Effects (nullifiers, private logs, tags) are recorded to see handshakes and tagging indexes.
import { Fr, Fq } from '@aztec-labs/aztec.js/fields';
import { NO_WAIT } from '@aztec-labs/aztec.js/contracts';
import { waitForTx } from '@aztec-labs/aztec.js/node';
import { TokenContract } from '@aztec-labs/noir-contracts.js/Token';
import { setup, extraWallet, attempt, report, sponsored } from './common.mjs';
import { freshAccount } from './mine.mjs';

const { node, wallet: w1 } = await setup(0);
const { wallet: w2 } = await extraWallet(node, []);
const { wallet: w3 } = await extraWallet(node, []);
const [secret, salt, sk] = [Fr.random(), Fr.random(), Fq.random()];
const A = (await w1.createSchnorrInitializerlessAccount(secret, salt, sk)).address;
const A2 = (await w2.createSchnorrInitializerlessAccount(secret, salt, sk)).address;
const [pm1, pm2] = [await sponsored(w1), await sponsored(w2)];
const M = await freshAccount(w1);
const X = await freshAccount(w3);
const out = { sameAddress: A.equals(A2), cases: {} };

const { contract: t1 } = await TokenContract.deploy(w1, M.from, 'Test', 'TST', 18).send({ from: M.from, fee: M.fee });
const inst = await node.getContract(t1.address);
await w2.registerContract(inst, TokenContract.artifact);
await w3.registerContract(inst, TokenContract.artifact);
const t2 = await TokenContract.at(t1.address, w2), t3 = await TokenContract.at(t1.address, w3);
const bal = async () => ({ pxe1: (await t1.methods.balance_of_private(A).simulate({ from: A })).result, pxe2: (await t2.methods.balance_of_private(A).simulate({ from: A })).result, X: (await t3.methods.balance_of_private(X.from).simulate({ from: X.from })).result });
const effects = async h => { const e = (await node.getTxEffect(h)).data; return { nullifiers: e.nullifiers.length, privateLogs: e.privateLogs.length, tags: e.privateLogs.map(l => String(l.fields[0]).slice(0, 12)) }; };
const send = async (t, amt, pm) => { const r = (await t.methods.transfer(X.from, amt).send({ from: A, fee: { paymentMethod: pm } })).receipt; return { status: r.status, ...(await effects(r.txHash)) }; };

await t1.methods.mint_to_private(A, 100n).send({ from: M.from, fee: M.fee });
out.balancesAfterMint = await attempt(bal);
// The minter M lives in PXE1, which also holds A, so PXE1 treats the mint's delivery as a self-send and tags it
// with the address-derived (M, A) secret instead of a handshake. PXE2 scans that secret only once it knows M.
await w2.registerSender(M.from, 'minter');
out.balancesAfterPxe2RegistersMinter = await attempt(bal);
out.cases['2_pxe1_sends_10'] = await attempt(() => send(t1, 10n, pm1));
out.balancesAfterPxe1Send = await attempt(bal);
out.cases['3_pxe2_sends_20_after'] = await attempt(() => send(t2, 20n, pm2));
out.balancesAfterPxe2Send = await attempt(bal);

async function proveOnly(t, amt, pm) {
  const orig = node.sendTx; let captured;
  node.sendTx = async tx => { captured = tx; };
  try { await t.methods.transfer(X.from, amt).send({ from: A, fee: { paymentMethod: pm }, wait: NO_WAIT }); } finally { node.sendTx = orig; }
  return captured;
}
out.cases['4_concurrent'] = await attempt(async () => {
  const [a, b] = [await proveOnly(t1, 5n, pm1), await proveOnly(t2, 7n, pm2)];
  const res = {};
  for (const [k, tx] of [['pxe1_tx', a], ['pxe2_tx', b]]) {
    res[k] = await attempt(async () => { await node.sendTx(tx); const r = await waitForTx(node, tx.getTxHash()); return { status: r.status, ...(await effects(r.txHash)) }; });
  }
  const n1 = a.data.getNonEmptyNullifiers?.().map(String) ?? [];
  const n2 = b.data.getNonEmptyNullifiers?.().map(String) ?? [];
  res.sharedNullifiers = n1.filter(n => n2.includes(n)).length;
  return res;
});
out.balancesEnd = await attempt(bal);
report(out);
process.exit(0);
