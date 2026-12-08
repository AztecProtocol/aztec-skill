// Shared helpers for the build-check scripts: connect to the local network, make an ephemeral
// EmbeddedWallet with proving off, create the prefunded Schnorr test accounts, load artifacts.
import { readFileSync } from 'node:fs';
import { createAztecNodeClient, waitForNode } from '@aztec-labs/aztec.js/node';
import { EmbeddedWallet } from '@aztec-labs/wallets/embedded';
import { getInitialTestAccountsData } from '@aztec-labs/accounts/testing';
import { loadContractArtifact } from '@aztec-labs/aztec.js/abi';

export const CHECK_DIR = process.env.CHECK_DIR ?? '.';
export const load = p => loadContractArtifact(JSON.parse(readFileSync(p, 'utf8')));

export async function setup(nAccounts = 2) {
  const node = createAztecNodeClient(process.env.AZTEC_NODE_URL ?? 'http://localhost:8080');
  await waitForNode(node);
  const wallet = await EmbeddedWallet.create(node, { ephemeral: true, pxe: { proverEnabled: false } });
  const accts = await getInitialTestAccountsData();
  const addrs = [];
  for (const a of accts.slice(0, nAccounts)) {
    addrs.push((await wallet.createSchnorrInitializerlessAccount(a.secret, a.salt, a.signingKey)).address);
  }
  return { node, wallet, accounts: addrs, accountsData: accts };
}

// Run fn; return { ok: true, value } or { ok: false, error: message }. Used for cases expected to fail.
export async function attempt(fn) {
  try {
    return { ok: true, value: await fn() };
  } catch (e) {
    if (process.env.DEBUG_STACK) console.error('ATTEMPT-ERROR', e?.stack);
    return { ok: false, error: String(e?.message ?? e).split('\n').slice(0, 3).join(' | ') };
  }
}

export function report(results) {
  console.log(JSON.stringify(results, (k, v) => (typeof v === 'bigint' ? v.toString() : v), 2));
}

// The local network deploys a SponsoredFPC that pays any fee. Register it and return a payment method.
export async function sponsored(wallet) {
  const { getContractInstanceFromInstantiationParams } = await import('@aztec-labs/aztec.js/contracts');
  const { Fr } = await import('@aztec-labs/aztec.js/fields');
  const { SPONSORED_FPC_SALT } = await import('@aztec-labs/constants');
  const { SponsoredFPCContract } = await import('@aztec-labs/noir-contracts.js/SponsoredFPC');
  const { SponsoredFeePaymentMethod } = await import('@aztec-labs/aztec.js/fee');
  const fpc = await getContractInstanceFromInstantiationParams(SponsoredFPCContract.artifact, { salt: new Fr(SPONSORED_FPC_SALT) });
  await wallet.registerContract(fpc, SponsoredFPCContract.artifact);
  return new SponsoredFeePaymentMethod(fpc.address);
}

// Make the local network build a block: an empty transaction (no app calls) from a funded account.
// The local network builds blocks only when transactions arrive.
export async function produceBlock(wallet, from) {
  const { ExecutionPayload } = await import('@aztec-labs/stdlib/tx');
  await wallet.sendTx(ExecutionPayload.empty(), { from });
}

// Bridge Fee Juice from L1 (anvil test mnemonic) to `recipient` with a chosen secretHash, as
// FeeJuicePortal.depositToAztecPublic does. Returns { amount, leafIndex, messageHash } once the
// L1-to-L2 message is ready to consume (blocks are produced with produceBlock while waiting).
export async function bridgeFeeJuiceWithSecretHash(node, recipient, secretHash, makeBlock) {
  const { createExtendedL1Client } = await import('@aztec-labs/ethereum/client');
  const { L1FeeJuicePortalManager } = await import('@aztec-labs/aztec.js/ethereum');
  const { FeeJuicePortalAbi } = await import('@aztec-foundation/l1-artifacts/FeeJuicePortalAbi');
  const { extractEvent } = await import('@aztec-labs/ethereum/utils');
  const { isL1ToL2MessageReady } = await import('@aztec-labs/aztec.js/messaging');
  const { createLogger } = await import('@aztec-labs/foundation/log');
  const { Fr } = await import('@aztec-labs/aztec.js/fields');
  const { getContract } = await import('viem');
  const logger = createLogger('build-check:bridge');
  const l1 = createExtendedL1Client([process.env.L1_RPC_URL ?? 'http://127.0.0.1:8545'], 'test test test test test test test test test test test junk');
  const { l1ContractAddresses: { feeJuicePortalAddress, feeJuiceAddress, feeAssetHandlerAddress } } = await node.getNodeInfo();
  const handler = feeAssetHandlerAddress && !feeAssetHandlerAddress.isZero() ? feeAssetHandlerAddress : undefined;
  const mgr = new L1FeeJuicePortalManager(feeJuicePortalAddress, feeJuiceAddress, handler, l1, logger);
  const tm = mgr.getTokenManager();
  const amount = await tm.getMintAmount();
  await tm.mint(l1.account.address);
  await tm.approve(amount, feeJuicePortalAddress.toString(), 'FeeJuice Portal');
  const portal = getContract({ address: feeJuicePortalAddress.toString(), abi: FeeJuicePortalAbi, client: l1 });
  const h = await portal.write.depositToAztecPublic([recipient.toString(), amount, secretHash.toString()]);
  const rcpt = await l1.waitForTransactionReceipt({ hash: h });
  const log = extractEvent(rcpt.logs, feeJuicePortalAddress.toString(), FeeJuicePortalAbi, 'DepositToAztecPublic',
    l => l.args.amount === amount && l.args.to?.toLowerCase() === recipient.toString().toLowerCase(), logger);
  const messageHash = Fr.fromString(log.args.key);
  const leafIndex = new Fr(log.args.index);
  for (let i = 0; i < 60; i++) {
    if (await isL1ToL2MessageReady(node, messageHash)) return { amount, leafIndex, messageHash };
    await makeBlock();
  }
  throw new Error('L1-to-L2 message never became ready');
}

// A second (third...) PXE: a separate ephemeral EmbeddedWallet holding only the test accounts at
// the given indexes of getInitialTestAccountsData().
export async function extraWallet(node, indexes) {
  const wallet = await EmbeddedWallet.create(node, { ephemeral: true, pxe: { proverEnabled: false } });
  const accts = await getInitialTestAccountsData();
  const addrs = [];
  for (const i of indexes) {
    const a = accts[i];
    addrs.push((await wallet.createSchnorrInitializerlessAccount(a.secret, a.salt, a.signingKey)).address);
  }
  return { wallet, accounts: addrs };
}

const rpc = async (url, method, params = []) =>
  (await (await fetch(url, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ jsonrpc: '2.0', id: 1, method, params }) })).json()).result;
export const nodeRpc = (method, params) => rpc(process.env.AZTEC_NODE_URL ?? 'http://localhost:8080', method, params);
export const l1Rpc = (method, params) => rpc(process.env.L1_RPC_URL ?? 'http://127.0.0.1:8545', method, params);

// Warp L2 time on the local network, then let the finalized tip catch up. Found while running B18:
// right after a large warp, the finalized block lags the proven block, and a PXE sync then fails
// with "Highest aged index (N) must not exceed highest finalized index (M)". Mining L1 blocks
// (anvil_mine) moves the finalized tip up.
export async function warpAndSettle(wallet, from, seconds) {
  await nodeRpc('aztecDebug_warpL2TimeAtLeastBy', [seconds]);
  await produceBlock(wallet, from).catch(() => {});
  for (let i = 0; i < 30; i++) {
    await l1Rpc('anvil_mine', ['0x40']);
    const [p, f] = [await nodeRpc('node_getBlockNumber', ['proven']), await nodeRpc('node_getBlockNumber', ['finalized'])];
    if (f >= p) return { proven: p, finalized: f };
    await new Promise(r => setTimeout(r, 2000));
  }
  throw new Error('finalized tip did not catch up');
}
