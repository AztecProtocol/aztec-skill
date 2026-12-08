// B18: just-in-time publication for an upgradeable account.
// The account (stock SchnorrAccount plus update_to) is deployed universally (deployer zero) WITHOUT
// publishing its class or instance, and transacts privately. Later another account (alice) publishes
// the v1 class, the account's instance and the v2 class; the account calls its own update_to(v2);
// after the 86400 s default delay (warped on the local network) it transacts with the v2 class.
// Controls: update_to before publication fails ("msg.sender is not deployed"); only_in_v2 fails
// before the delay has passed.
import { AccountManager } from '@aztec-labs/aztec.js/wallet';
import { Contract, getContractClassFromArtifact } from '@aztec-labs/aztec.js/contracts';
import { publishContractClass, publishInstance } from '@aztec-labs/aztec.js/deployment';
import { Fr, Fq } from '@aztec-labs/aztec.js/fields';
import { SchnorrAccountContract } from '@aztec-labs/accounts/schnorr';
import { setup, load, attempt, report, sponsored, produceBlock, warpAndSettle, CHECK_DIR } from './common.mjs';

const v1 = load(`${CHECK_DIR}/target/upgradeable_account_v1-UpgradeableAccountV1.json`);
const v2 = load(`${CHECK_DIR}/target/upgradeable_account_v2-UpgradeableAccountV2.json`);
const { node, wallet, accounts: [alice] } = await setup(1);
const pm = await sponsored(wallet);

class UpgradeableAccountContract extends SchnorrAccountContract {
  getContractArtifact() { return Promise.resolve(v1); }
}
const secret = Fr.random(), salt = Fr.random(), signingKey = Fq.random();
const mgr = await AccountManager.create(wallet, secret, new UpgradeableAccountContract(signingKey), { salt });
const instance = mgr.getInstance();
const addr = instance.address;
await wallet.registerContract(instance, v1, secret);
// Teach the EmbeddedWallet this custom account: use it for signing; simulate it with the Schnorr stub.
const origGet = wallet.getAccountFromAddress.bind(wallet);
wallet.getAccountFromAddress = async a => (a.equals(addr) ? mgr.getAccount() : origGet(a));
const origRetrieve = wallet.walletDB.retrieveAccount.bind(wallet.walletDB);
wallet.walletDB.retrieveAccount = async a => (a.equals(addr) ? { type: 'schnorr', secretKey: secret, salt, signingKey } : origRetrieve(a));
// (The account is deliberately not added to wallet.getAccounts(): EmbeddedWallet would then swap its
// class for a stub during other simulations that have it in scope.)
// EmbeddedWallet simulates accounts by swapping in a stub class, which hides the account's own
// functions (update_to, only_in_v2). For this account, simulate with BaseWallet's plain path instead.
let baseProto = Object.getPrototypeOf(wallet);
while (baseProto.constructor.name !== 'BaseWallet') baseProto = Object.getPrototypeOf(baseProto);
const origSim = wallet.simulateViaEntrypoint.bind(wallet);
wallet.simulateViaEntrypoint = (payload, opts) =>
  typeof opts.from?.equals === 'function' && opts.from.equals(addr) ? baseProto.simulateViaEntrypoint.call(wallet, payload, opts) : origSim(payload, opts);

const out = { account: String(addr), deployer: String(instance.deployer), cases: {} };
// 1. deploy without publishing (DeployAccountMethod defaults skip class and instance publication)
out.cases['1_deploy_unpublished'] = await attempt(async () => (await (await mgr.getDeployMethod()).send({ from: alice })).receipt.status);
out.publishedAfterDeploy = !!(await node.getContract(addr));
const acct = await Contract.at(addr, v1, wallet);
const v2ClassId = (await getContractClassFromArtifact(v2)).id;
// 2. private transaction from the unpublished account (a call to itself that only touches private state)
out.cases['2_private_tx_while_unpublished'] = await attempt(async () => {
  const { ExecutionPayload } = await import('@aztec-labs/stdlib/tx');
  const { mergeExecutionPayloads } = await import('@aztec-labs/stdlib/tx');
  return (await wallet.sendTx(mergeExecutionPayloads([await pm.getExecutionPayload(), ExecutionPayload.empty()]), { from: addr })).receipt.status;
});
// control: update before publication must fail in the registry
out.cases['3_control_update_before_publication'] = await attempt(async () => (await acct.methods.update_to(v2ClassId).send({ from: addr, fee: { paymentMethod: pm } })).receipt.status);
// 4. alice publishes v1 class, the instance, and the v2 class
// (classes are content-addressed: if an earlier run on this network already published one, skip it)
const publishClass = async art => (await wallet.getContractClassMetadata((await getContractClassFromArtifact(art)).id)).isContractClassPubliclyRegistered
  ? 'already published' : (await (await publishContractClass(wallet, art)).send({ from: alice })).receipt.status;
out.cases['4a_alice_publishes_v1_class'] = await attempt(() => publishClass(v1));
out.cases['4b_alice_publishes_instance'] = await attempt(async () => (await publishInstance(wallet, instance).send({ from: alice })).receipt.status);
out.publishedAfter4b = !!(await node.getContract(addr));
out.cases['4c_alice_publishes_v2_class'] = await attempt(() => publishClass(v2));
// 5. the account schedules its own upgrade
out.cases['5_account_update_to_v2'] = await attempt(async () => (await acct.methods.update_to(v2ClassId).send({ from: addr, fee: { paymentMethod: pm } })).receipt.status);
await wallet.registerContract(instance, v2);
const acctV2 = await Contract.at(addr, v2, wallet);
out.cases['6_control_v2_call_before_delay'] = await attempt(async () => (await acctV2.methods.only_in_v2().send({ from: addr, fee: { paymentMethod: pm } })).receipt.status);
// 7. warp past the default delay, then transact with the new class
out.afterWarp = await warpAndSettle(wallet, alice, 86400 + 120);
await produceBlock(wallet, alice);
out.cases['7_v2_call_after_delay'] = await attempt(async () => (await acctV2.methods.only_in_v2().send({ from: addr, fee: { paymentMethod: pm } })).receipt.status);
out.cases['8_plain_tx_after_upgrade'] = await attempt(async () => {
  const { ExecutionPayload, mergeExecutionPayloads } = await import('@aztec-labs/stdlib/tx');
  return (await wallet.sendTx(mergeExecutionPayloads([await pm.getExecutionPayload(), ExecutionPayload.empty()]), { from: addr })).receipt.status;
});
report(out);
process.exit(0);
