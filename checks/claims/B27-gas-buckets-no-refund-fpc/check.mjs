// B27: gas used by the common calls of three stock v6 apps (Token, NFT, AMM) and one private-only call, so that
// gas-limit buckets for a no-refund FPC can be picked from data. Every figure is `gasUsed` from
// simulate({ includeMetadata: true }) on the local network, with the SponsoredFPC as fee payer (a private
// fee call with no public part, like a no-refund FPC's pay_fee), from a fresh initializerless account.
// The account sends the setup transactions itself through the SponsoredFPC. Gas does not depend on the network.
// Output: one row per call with billed L2 gas and DA gas, and teardown gas (0 here: no refund, no teardown).
import { Contract } from '@aztec-labs/aztec.js/contracts';
import { Fr, Fq } from '@aztec-labs/aztec.js/fields';
import { TokenContract } from '@aztec-labs/noir-contracts.js/Token';
import { NFTContract } from '@aztec-labs/noir-contracts.js/NFT';
import { AMMContract } from '@aztec-labs/noir-contracts.js/AMM';
import { getContractInstanceFromInstantiationParams } from '@aztec-labs/stdlib/contract';
import { createAztecNodeClient, waitForNode } from '@aztec-labs/aztec.js/node';
import { EmbeddedWallet } from '@aztec-labs/wallets/embedded';
import { load, report, attempt, sponsored } from './common.mjs';

const node = createAztecNodeClient(process.env.AZTEC_NODE_URL ?? 'http://localhost:8080');
await waitForNode(node);
const wallet = await EmbeddedWallet.create(node, { ephemeral: true, pxe: { proverEnabled: false } });
const me = (await wallet.createSchnorrInitializerlessAccount(Fr.random(), Fr.random(), Fq.random())).address;
const bob = (await wallet.createSchnorrInitializerlessAccount(Fr.random(), Fr.random(), Fq.random())).address;
const paymentMethod = await sponsored(wallet);
const fee = { paymentMethod };
const send = (i, extra = {}) => i.send({ from: me, fee, ...extra });
const rows = {};
async function gas(name, i, extra = {}) {
  const r = await attempt(async () => {
    const s = await i.simulate({ from: me, fee, includeMetadata: true, ...extra });
    const g = s.gasUsed;
    return { l2: g.billedGas.l2Gas, da: g.billedGas.daGas, publicL2: g.publicGas.l2Gas, teardownL2: g.teardownGas.l2Gas };
  });
  rows[name] = r.ok ? r.value : r;
  console.error(name, JSON.stringify(rows[name]));
}

// Private-only call with no notes: B25's one_mode (registered, never deployed). Lower bound for a private call.
const b25 = load(`${process.env.CHECK_DIR}/../B25-app-call-cost-pow2/contract/target/b25_call_cost-B25CallCost.json`);
const b25i = await getContractInstanceFromInstantiationParams(b25, { salt: Fr.random() });
await wallet.registerContract(b25i, b25);
const b25c = await Contract.at(b25i.address, b25, wallet);
await gas('private-only: no notes, no public (B25 one_mode)', b25c.methods.one_mode(1n));

// Token
const { contract: token } = await send(TokenContract.deploy(wallet, me, 'T', 'T', 18));
await send(token.methods.mint_to_public(me, 10_000n));
for (let k = 0; k < 3; k++) await send(token.methods.mint_to_private(me, 100n));
await gas('token: mint_to_private', token.methods.mint_to_private(me, 100n));
await gas('token: transfer (private, 1 input note)', token.methods.transfer(bob, 10n));
await gas('token: transfer (private, 3 input notes)', token.methods.transfer(bob, 250n));
await gas('token: transfer_in_public', token.methods.transfer_in_public(me, bob, 10n, 0n));
await gas('token: transfer_to_public', token.methods.transfer_to_public(me, bob, 10n, 0n));
await gas('token: transfer_to_private', token.methods.transfer_to_private(bob, 10n));

// NFT
const { contract: nft } = await send(NFTContract.deploy(wallet, me, 'N', 'N'));
await send(nft.methods.mint(me, 1n));
await send(nft.methods.mint(me, 2n));
await send(nft.methods.transfer_to_private(me, 2n));
await gas('nft: mint (public)', nft.methods.mint(me, 3n));
await gas('nft: transfer_to_private', nft.methods.transfer_to_private(bob, 1n));
await gas('nft: transfer_in_private', nft.methods.transfer_in_private(me, bob, 2n, 0n));
await gas('nft: transfer_to_public', nft.methods.transfer_to_public(me, bob, 2n, 0n));

// AMM (stock v6 AMM with three stock tokens), add liquidity once, then simulate a swap and a second add_liquidity
const { contract: t0 } = await send(TokenContract.deploy(wallet, me, 'A', 'A', 18));
const { contract: t1 } = await send(TokenContract.deploy(wallet, me, 'B', 'B', 18));
const { contract: lt } = await send(TokenContract.deploy(wallet, me, 'L', 'L', 18));
const { contract: amm } = await send(AMMContract.deploy(wallet, t0.address, t1.address, lt.address));
await send(lt.methods.set_minter(amm.address, true));
await send(t0.methods.mint_to_private(me, 1_000_000n));
await send(t1.methods.mint_to_private(me, 1_000_000n));
async function addLiq(a0, a1, simulateOnly) {
  const nonce = Fr.random();
  const w0 = await wallet.createAuthWit(me, { caller: amm.address, action: t0.methods.transfer_to_public_and_prepare_private_balance_increase(me, amm.address, a0, nonce) });
  const w1 = await wallet.createAuthWit(me, { caller: amm.address, action: t1.methods.transfer_to_public_and_prepare_private_balance_increase(me, amm.address, a1, nonce) });
  const i = amm.methods.add_liquidity(a0, a1, a0 / 2n, a1 / 2n, nonce);
  if (simulateOnly) return gas('amm: add_liquidity (second deposit)', i, { authWitnesses: [w0, w1] });
  return send(i, { authWitnesses: [w0, w1] });
}
await addLiq(400_000n, 400_000n, false);
await addLiq(10_000n, 10_000n, true);
{
  const nonce = Fr.random();
  const amountIn = 1_000n;
  const w = await wallet.createAuthWit(me, { caller: amm.address, action: t0.methods.transfer_to_public(me, amm.address, amountIn, nonce) });
  await gas('amm: swap_exact_tokens_for_tokens', amm.methods.swap_exact_tokens_for_tokens(t0.address, t1.address, amountIn, 1n, nonce), { authWitnesses: [w] });
}
report({ rows, nodeTxsLimits: (await node.getNodeInfo()).txsLimits });
process.exit(0);
