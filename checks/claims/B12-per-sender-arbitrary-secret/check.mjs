// B12: a per-sender arbitrary tagging secret from the contact exchange.
// Recipient R (own PXE) makes one random secret point per sender, registers it with
// pxe.registerTaggingSecretSource({ kind: 'arbitrary-secret', recipient: R, secret }), and hands it over
// (in a real app: a QR code or request). Each sender's PXE has a resolveTaggingSecretStrategy hook that
// returns { type: 'arbitrary-secret', secret } for R. Senders make ordinary private Token.transfers.
// Cases:
//   1. R discovers both senders' notes with no handshake (and no tagging-source registration of
//      either sender's address).
//   2. removeTaggingSecretSource(secret1), then S1 sends again: R must NOT find it (control);
//      re-register: R finds it (positive control that the note is there).
//   3. Equal-tag case: S1 and S2 both use one shared secret for recipient R2 on the same token: compare
//      the tags (first field of each private log) of their transfers, sent one after the other.
//   4. The same with R3, but both senders prove before either transfer lands (concurrent sends).
import { Fr } from '@aztec-labs/aztec.js/fields';
import { Point } from '@aztec-labs/foundation/curves/grumpkin';
import { TokenContract } from '@aztec-labs/noir-contracts.js/Token';
import { EmbeddedWallet } from '@aztec-labs/wallets/embedded';
import { setup, attempt, report } from './common.mjs';
import { NO_WAIT } from '@aztec-labs/aztec.js/contracts';
import { waitForTx } from '@aztec-labs/aztec.js/node';
import { freshAccount } from './mine.mjs';

const { node, wallet: rW } = await setup(0); // recipient PXE (no hook)
// Sender PXEs, each with a hook that returns the secret it was handed for a recipient.
const handed = [new Map(), new Map()];
const hookCalls = [[], []];
const senderWallet = i => EmbeddedWallet.create(node, { ephemeral: true, pxe: { proverEnabled: false, hooks: {
  resolveTaggingSecretStrategy: async req => {
    const s = handed[i].get(req.recipient.toString());
    hookCalls[i].push({ recipient: String(req.recipient), deliveryMode: String(req.deliveryMode), strategy: s ? 'arbitrary-secret' : 'non-interactive-handshake' });
    return s ? { type: 'arbitrary-secret', secret: s } : { type: 'non-interactive-handshake' };
  } } } });
const [s1W, s2W] = [await senderWallet(0), await senderWallet(1)];
const R = await freshAccount(rW), R2 = await freshAccount(rW), R3 = await freshAccount(rW);
const S1 = await freshAccount(s1W), S2 = await freshAccount(s2W);
const out = { cases: {} };

const { contract: token1 } = await TokenContract.deploy(s1W, S1.from, 'Test', 'TST', 18).send({ from: S1.from, fee: S1.fee });
await token1.methods.mint_to_private(S1.from, 1000n).send({ from: S1.from, fee: S1.fee });
await token1.methods.mint_to_private(S2.from, 1000n).send({ from: S1.from, fee: S1.fee });
const inst = await node.getContract(token1.address);
await s2W.registerContract(inst, TokenContract.artifact);
await rW.registerContract(inst, TokenContract.artifact);
const token2 = await TokenContract.at(token1.address, s2W);
const tokenR = await TokenContract.at(token1.address, rW);
const bal = async who => (await tokenR.methods.balance_of_private(who).simulate({ from: who })).result;
const effects = async txHash => { const e = (await node.getTxEffect(txHash)).data; return { nullifiers: e.nullifiers.length, privateLogs: e.privateLogs.length, tags: e.privateLogs.map(l => String(l.fields[0])) }; };
const send = async (t, to, amt, S) => { const r = (await t.methods.transfer(to, amt).send({ from: S.from, fee: S.fee })).receipt; return { status: r.status, ...(await effects(r.txHash)) }; };

// Contact exchange: R makes and registers one secret per sender
const secret1 = await Point.random(), secret2 = await Point.random();
const src1 = { kind: 'arbitrary-secret', recipient: R.from, secret: secret1 };
const src2 = { kind: 'arbitrary-secret', recipient: R.from, secret: secret2 };
await rW.pxe.registerTaggingSecretSource(src1);
await rW.pxe.registerTaggingSecretSource(src2);
handed[0].set(R.from.toString(), secret1);
handed[1].set(R.from.toString(), secret2);

out.cases['1a_S1_transfer_11'] = await attempt(() => send(token1, R.from, 11n, S1));
out.cases['1b_S2_transfer_22'] = await attempt(() => send(token2, R.from, 22n, S2));
out.R_balance_after_1 = await attempt(() => bal(R.from));
out.R_sources = (await rW.pxe.getTaggingSecretSources({})).map(s => s.kind);
out.R_handshake_sources = (await rW.pxe.getTaggingSecretSources({ kind: 'handshake' })).length;

// Removal control
await rW.pxe.removeTaggingSecretSource(src1);
out.cases['2a_S1_transfer_5_after_removal'] = await attempt(() => send(token1, R.from, 5n, S1));
out.R_balance_after_removal = await attempt(() => bal(R.from));
await rW.pxe.registerTaggingSecretSource(src1);
out.R_balance_after_reregister = await attempt(() => bal(R.from));

// Equal-tag case: one shared secret for R2, used by both senders on the same token
const shared = await Point.random();
await rW.pxe.registerTaggingSecretSource({ kind: 'arbitrary-secret', recipient: R2.from, secret: shared });
handed[0].set(R2.from.toString(), shared);
handed[1].set(R2.from.toString(), shared);
const e1 = await attempt(() => send(token1, R2.from, 7n, S1));
const e2 = await attempt(() => send(token2, R2.from, 9n, S2));
out.cases['3a_S1_to_R2_shared'] = e1;
out.cases['3b_S2_to_R2_shared'] = e2;
if (e1.ok && e2.ok) out.equalTags = e1.value.tags.filter(t => e2.value.tags.includes(t));
out.R2_balance = await attempt(() => bal(R2.from));

// Concurrent sends: capture both proven transactions before submitting either
async function proveOnly(interaction, opts) {
  const orig = node.sendTx; let captured;
  node.sendTx = async tx => { captured = tx; };
  try { await interaction.send({ ...opts, wait: NO_WAIT }); } finally { node.sendTx = orig; }
  return captured;
}
const shared3 = await Point.random();
await rW.pxe.registerTaggingSecretSource({ kind: 'arbitrary-secret', recipient: R3.from, secret: shared3 });
handed[0].set(R3.from.toString(), shared3);
handed[1].set(R3.from.toString(), shared3);
out.cases['4_concurrent'] = await attempt(async () => {
  const t1 = await proveOnly(token1.methods.transfer(R3.from, 3n), { from: S1.from, fee: S1.fee });
  const t2 = await proveOnly(token2.methods.transfer(R3.from, 4n), { from: S2.from, fee: S2.fee });
  await node.sendTx(t1); await node.sendTx(t2);
  const [r1, r2] = [await waitForTx(node, t1.getTxHash()), await waitForTx(node, t2.getTxHash())];
  const [x1, x2] = [await effects(r1.txHash), await effects(r2.txHash)];
  return { status: [r1.status, r2.status], equalTags: x1.tags.filter(t => x2.tags.includes(t)) };
});
out.R3_balance = await attempt(() => bal(R3.from));
out.hookCallCounts = hookCalls.map(h => h.length);
report(out);
process.exit(0);
