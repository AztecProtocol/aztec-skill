// B1: can a stock account call another contract's public function with hide_msg_sender = true?
// Builds the FunctionCall by hand (aztec.js's getFunctionCall() hard-codes hideMsgSender: false),
// wraps it in an ExecutionPayload and sends it through the account entrypoint.
// Cases:
//   1. hidden call to require_hidden() from the initializerless Schnorr test account: expect it lands.
//   2. control: normal call (flag false) to require_hidden(): expect revert "msg_sender is visible".
//   3. control: hidden call to require_visible(): expect revert "msg_sender is hidden".
//   4. negative: hidden flag on a private call: expect the entrypoint assert to reject it.
//   5. repeat case 1 from a freshly deployed stock Schnorr account (with an initializer).
import { Contract } from '@aztec-labs/aztec.js/contracts';
import { FunctionCall } from '@aztec-labs/stdlib/abi';
import { ExecutionPayload, mergeExecutionPayloads } from '@aztec-labs/stdlib/tx';
import { Fr, Fq } from '@aztec-labs/aztec.js/fields';
import { setup, load, attempt, report, sponsored, CHECK_DIR } from './common.mjs';

const art = load(`${CHECK_DIR}/contract/target/hidden_sender_probe-HiddenSenderProbe.json`);
const { wallet, accounts, node } = await setup(2);
const [alice] = accounts;
const { contract: probe } = await Contract.deploy(wallet, art, [], undefined).send({ from: alice });

async function callWithFlag(interaction, hide, from, paymentMethod) {
  const fc = await interaction.getFunctionCall();
  const hidden = FunctionCall.from({ ...fc, hideMsgSender: hide });
  let payload = new ExecutionPayload([hidden], [], [], []);
  // with a fee payment method, its calls go first, as aztec.js's interaction.request() does
  if (paymentMethod) payload = mergeExecutionPayloads([await paymentMethod.getExecutionPayload(), payload]);
  const r = await wallet.sendTx(payload, { from });
  return { status: r.receipt?.status ?? r.status, txHash: String(r.receipt?.txHash ?? r.txHash) };
}
const view = async () => (await probe.methods.hidden_calls().simulate({ from: alice })).result ?? (await probe.methods.hidden_calls().simulate({ from: alice }));

const out = { cases: {} };
out.cases['1_hidden_public_initializerless'] = await attempt(() => callWithFlag(probe.methods.require_hidden(), true, alice));
out.hiddenCallsAfter1 = String(await view());
out.cases['2_control_flag_false'] = await attempt(() => callWithFlag(probe.methods.require_hidden(), false, alice));
out.cases['3_control_hidden_to_require_visible'] = await attempt(() => callWithFlag(probe.methods.require_visible(), true, alice));
out.cases['4_hidden_flag_on_private_call'] = await attempt(() => callWithFlag(probe.methods.private_noop(), true, alice));

// 5. a stock Schnorr account (schnorr_account_contract, deployed with its initializer), deploy paid by alice;
//    the new account has no Fee Juice, so its call pays through the local network's SponsoredFPC
const mgr = await wallet.createSchnorrAccount(Fr.random(), Fr.random(), Fq.random(), 'stock');
const dep = await mgr.getDeployMethod();
await dep.send({ from: alice });
out.stockAccount = String(mgr.address);
const pm = await sponsored(wallet);
out.cases['5_hidden_public_stock_schnorr'] = await attempt(() => callWithFlag(probe.methods.require_hidden(), true, mgr.address, pm));
out.hiddenCallsAfter5 = String(await view());
report(out);
process.exit(0);
