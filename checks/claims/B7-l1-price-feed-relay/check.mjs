// B7: an L1 price feed relayed to L2 by an L1-to-L2 message.
// L1: MockFeed holds a price; PriceRelay (the portal) reads it and sends
// sha256ToField(abi.encodeWithSignature("price(uint256,uint256)", price, updatedAt)) to the L2 PriceOracle.
// L2: PriceOracle.update_price consumes the message (sender must be the portal) and schedules the
// price in a DelayedPublicMutable (3600 s, the v6.0.0 minimum); private code reads it after the delay.
// Cases: two portal messages (price 100 then 200); one message with the same layout sent straight to
// the Inbox by an L1 account that is not the portal.
// Controls that must fail: the non-portal message; a forged price with a real leaf index; consuming
// the same message twice; consuming the older message after the newer one (stale check).
// The relayer is a fresh account with no role in the oracle: anyone holding the leaf index can relay.
// Note: warps L2 time by 3,660 s on the shared network.
import { readFileSync } from 'node:fs';
import { Contract } from '@aztec-labs/aztec.js/contracts';
import { Fr } from '@aztec-labs/aztec.js/fields';
import { EthAddress } from '@aztec-labs/aztec.js/addresses';
import { isL1ToL2MessageReady } from '@aztec-labs/aztec.js/messaging';
import { computeSecretHash } from '@aztec-labs/stdlib/hash';
import { createWalletClient, createPublicClient, http, parseEventLogs, encodeAbiParameters, keccak256, toHex, sha256, concat, toFunctionSelector } from 'viem';
import { mnemonicToAccount } from 'viem/accounts';
import { foundry } from 'viem/chains';
import { setup, load, attempt, report, warpAndSettle, CHECK_DIR } from './common.mjs';
import { freshAccount } from './mine.mjs';

const oracleArt = load(`${CHECK_DIR}/contract/target/price_oracle-PriceOracle.json`);
const sol = n => JSON.parse(readFileSync(`${CHECK_DIR}/l1/out/PriceRelay.sol/${n}.json`, 'utf8'));
const [feedJ, relayJ] = [sol('MockFeed'), sol('PriceRelay')];

const { node, wallet } = await setup(0);
const me = await freshAccount(wallet);
const out = { cases: {} };

// L1 side: account index 7 of the anvil test mnemonic (not used by the node or the other checks)
const mnemonic = 'test test test test test test test test test test test junk';
const l1Account = mnemonicToAccount(mnemonic, { addressIndex: 7 });
const l1 = createWalletClient({ account: l1Account, chain: foundry, transport: http(process.env.L1_RPC_URL ?? 'http://127.0.0.1:8545') });
const pub = createPublicClient({ chain: foundry, transport: http(process.env.L1_RPC_URL ?? 'http://127.0.0.1:8545') });
const deploy = async (j, args) => (await pub.waitForTransactionReceipt({ hash: await l1.deployContract({ abi: j.abi, bytecode: j.bytecode.object, args }) })).contractAddress;
const write = async (address, abi, functionName, args = []) => pub.waitForTransactionReceipt({ hash: await l1.writeContract({ address, abi, functionName, args }) });

const { l1ContractAddresses: { inboxAddress }, rollupVersion } = await node.getNodeInfo();
const SECRET = Fr.ZERO; // public secret: anyone may consume
const secretHash = await computeSecretHash(SECRET);
const feed = await deploy(feedJ, []);
const relay = await deploy(relayJ, [inboxAddress.toString(), BigInt(rollupVersion), feed, secretHash.toString()]);
out.l1 = { feed, relay, inbox: inboxAddress.toString() };

// L2 oracle bound to the portal
const { contract: oracle } = await Contract.deploy(wallet, oracleArt, [EthAddress.fromString(relay)]).send({ from: me.from, fee: me.fee });
out.oracle = String(oracle.address);
await write(relay, relayJ.abi, 'setL2Oracle', [oracle.address.toString()]);

const push = async price => {
  await write(feed, feedJ.abi, 'setPrice', [price]);
  const r = await write(relay, relayJ.abi, 'pushPrice');
  const ev = parseEventLogs({ abi: relayJ.abi, logs: r.logs, eventName: 'PriceSent' })[0].args;
  return { key: Fr.fromString(ev.key), index: ev.index, price: ev.price, updatedAt: ev.updatedAt };
};
const m1 = await push(100n);
await pub.request({ method: 'evm_mine', params: [] }).catch(() => {});
const m2 = await push(200n);
// A message with the same content layout, sent straight to the Inbox by the L1 account (not the portal)
const inboxAbi = [{ type: 'function', name: 'sendL2Message', stateMutability: 'nonpayable', inputs: [{ name: 'r', type: 'tuple', components: [{ name: 'actor', type: 'bytes32' }, { name: 'version', type: 'uint256' }] }, { name: 'c', type: 'bytes32' }, { name: 's', type: 'bytes32' }], outputs: [{ type: 'bytes32' }, { type: 'uint256' }] },
  { type: 'event', name: 'MessageSent', inputs: [{ name: 'hash', type: 'bytes32', indexed: true }, { name: 'inboxRollingHash', type: 'bytes32' }, { name: 'bucketSeq', type: 'uint256' }, { name: 'message', type: 'tuple', components: [{ name: 'sender', type: 'tuple', components: [{ name: 'actor', type: 'address' }, { name: 'chainId', type: 'uint256' }] }, { name: 'recipient', type: 'tuple', components: [{ name: 'actor', type: 'bytes32' }, { name: 'version', type: 'uint256' }] }, { name: 'content', type: 'bytes32' }, { name: 'secretHash', type: 'bytes32' }, { name: 'index', type: 'uint256' }] }] }];
const t3 = m2.updatedAt + 1000n;
const enc = concat([toFunctionSelector('price(uint256,uint256)'), encodeAbiParameters([{ type: 'uint256' }, { type: 'uint256' }], [999n, t3])]);
const content3 = concat(['0x00', sha256(enc).slice(0, 64)]); // sha256ToField: 0x00 || first 31 bytes
const r3 = await write(inboxAddress.toString(), inboxAbi, 'sendL2Message', [{ actor: oracle.address.toString(), version: BigInt(rollupVersion) }, content3, secretHash.toString()]);
const ev3 = parseEventLogs({ abi: inboxAbi, logs: r3.logs, eventName: 'MessageSent' })[0].args;
const m3 = { key: Fr.fromString(ev3.hash), index: ev3.message.index, price: 999n, updatedAt: t3 };
out.messages = { m1, m2, m3 };

for (const m of [m1, m2, m3]) {
  let ok = false;
  for (let i = 0; i < 40 && !ok; i++) { ok = await isL1ToL2MessageReady(node, m.key); if (!ok) await me.block(); }
  if (!ok) throw new Error(`message ${m.key} never became ready`);
}

const relayer = await freshAccount(wallet); // no role in the oracle
const upd = (price, t, idx) => attempt(async () => (await oracle.methods.update_price(price, t, idx).send({ from: relayer.from, fee: relayer.fee })).receipt.status);
const pubView = async (m) => (await oracle.methods[m]().simulate({ from: me.from })).result;
out.cases['1_control_message_not_from_portal'] = await upd(m3.price, m3.updatedAt, new Fr(m3.index));
out.cases['2_control_forged_price_real_index'] = await upd(150n, m2.updatedAt, new Fr(m2.index));
out.cases['3_relay_newer_price_by_anyone'] = await upd(m2.price, m2.updatedAt, new Fr(m2.index));
out.cases['4_control_consume_twice'] = await upd(m2.price, m2.updatedAt, new Fr(m2.index));
out.cases['5_control_older_message_after_newer'] = await upd(m1.price, m1.updatedAt, new Fr(m1.index));
out.scheduled = await attempt(() => pubView('get_scheduled_price'));
out.cases['6_private_read_before_delay'] = await attempt(() => pubView('get_price_private'));
out.warp = await warpAndSettle(wallet, me.from, 3660);
await me.block();
out.cases['7_private_read_after_delay'] = await attempt(() => pubView('get_price_private'));
out.cases['8_public_read_after_delay'] = await attempt(() => pubView('get_price_public'));
report(out);
process.exit(0);
