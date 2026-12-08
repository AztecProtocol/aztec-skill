// B14: can the PrivateFPC cold start pay for a new account's own deployment?
// aztec.js's self-paid deploy (from: NO_FROM) wraps the payment method in
// AccountEntrypointMetaPaymentMethod, so the fee calls run inside the new account's entrypoint
// after its constructor. If so, mint_and_pay_fee sees the new account as msg_sender.
// Cases:
//   1. control: deposit bound to alice as claimer, then the new account self-deploys with it:
//      expect failure (the FPC recomputes the claim nullifier with msg_sender = new account).
//   2. deposit bound to the new account; self-deploy of a stock Schnorr account (with initializer)
//      paying through the cold start: expect it lands, the account is initialized, and the FPC
//      credit (amount - declared max fee) belongs to the new account, not to alice.
import { Contract } from '@aztec-labs/aztec.js/contracts';
import { NO_FROM } from '@aztec-labs/aztec.js/account';
import { Fr, Fq } from '@aztec-labs/aztec.js/fields';
import { FunctionCall, FunctionSelector, FunctionType } from '@aztec-labs/stdlib/abi';
import { ExecutionPayload } from '@aztec-labs/stdlib/tx';
import { Gas, GasFees, GasSettings } from '@aztec-labs/stdlib/gas';
import { ProtocolContractAddress } from '@aztec-labs/protocol-contracts';
import { poseidon2HashWithSeparator } from '@aztec-labs/foundation/crypto/sync';
import { computeSecretHash } from '@aztec-labs/stdlib/hash';
import { getFeeJuiceBalance } from '@aztec-labs/aztec.js/utils';
import { setup, load, attempt, report, produceBlock, bridgeFeeJuiceWithSecretHash, CHECK_DIR } from './common.mjs';

const DOM_SEP__FPC_BRIDGE_SECRET = 3952304070;
const art = load(`${CHECK_DIR}/../_vendor/private-fee-juice/target/private_contract-PrivateFPC.json`);
const { wallet, accounts, node } = await setup(2);
const [alice] = accounts;
const fpc = await Contract.deploy(wallet, art, [], undefined, { salt: Fr.random(), universalDeploy: true }).register();

// PrivateMintAndPayFeePaymentMethod, copied from the package (two calls, fee payer = FPC)
function coldStart(amount, secret, salt, leafIndex) {
  return {
    getAsset: () => Promise.reject(new Error('n/a')),
    getFeePayer: () => Promise.resolve(fpc.address),
    getGasSettings: () => undefined,
    getExecutionPayload: async () => new ExecutionPayload([
      FunctionCall.from({ name: 'claim', to: ProtocolContractAddress.FeeJuice, selector: await FunctionSelector.fromSignature('claim((Field),u128,Field,Field)'),
        type: FunctionType.PRIVATE, hideMsgSender: false, isStatic: false, args: [fpc.address.toField(), new Fr(amount), secret, leafIndex] }),
      FunctionCall.from({ name: 'mint_and_pay_fee', to: fpc.address, selector: await FunctionSelector.fromSignature('mint_and_pay_fee(u128,Field,Field)'),
        type: FunctionType.PRIVATE, hideMsgSender: false, isStatic: false, args: [new Fr(amount), salt, leafIndex] }),
    ], [], [], [], fpc.address),
  };
}
async function deposit(claimer) {
  const salt = Fr.random();
  const secret = poseidon2HashWithSeparator([salt, claimer], DOM_SEP__FPC_BRIDGE_SECRET);
  const { amount, leafIndex } = await bridgeFeeJuiceWithSecretHash(node, fpc.address, await computeSecretHash(secret), () => produceBlock(wallet, alice));
  return { amount, secret, salt, leafIndex };
}
const minFees = await node.getCurrentMinFees();
const maxFeesPerGas = new GasFees(minFees.feePerDaGas * 2n, minFees.feePerL2Gas * 2n);
const gasSettings = GasSettings.from({ maxFeesPerGas, maxPriorityFeesPerGas: GasFees.empty(), gasLimits: new Gas(50_000, 1_000_000), teardownGasLimits: new Gas(0, 0) });
const declaredMaxFee = 50_000n * maxFeesPerGas.feePerDaGas + 1_000_000n * maxFeesPerGas.feePerL2Gas;

const out = { cases: {} };
// case 1: deposit bound to alice, used by a new account's self-deploy
{
  const d = await deposit(alice);
  const mgr = await wallet.createSchnorrAccount(Fr.random(), Fr.random(), Fq.random(), 'wrong');
  const dep = await mgr.getDeployMethod();
  out.cases['1_control_deposit_bound_to_other'] = await attempt(async () =>
    (await dep.send({ from: NO_FROM, fee: { paymentMethod: coldStart(d.amount, d.secret, d.salt, d.leafIndex), gasSettings } })).receipt.status);
}
// case 2: deposit bound to the new account's address (known before deployment)
{
  const mgr = await wallet.createSchnorrAccount(Fr.random(), Fr.random(), Fq.random(), 'new');
  const newAddr = mgr.address;
  out.newAccount = String(newAddr);
  out.newAccountFeeJuiceBefore = await getFeeJuiceBalance(newAddr, node);
  const d = await deposit(newAddr);
  out.amount = d.amount;
  const dep = await mgr.getDeployMethod();
  out.cases['2_self_deploy_paid_by_cold_start'] = await attempt(async () => {
    const r = await dep.send({ from: NO_FROM, fee: { paymentMethod: coldStart(d.amount, d.secret, d.salt, d.leafIndex), gasSettings } });
    return { status: r.receipt.status, transactionFee: r.receipt.transactionFee };
  });
  if (out.cases['2_self_deploy_paid_by_cold_start'].ok) {
    const meta = await wallet.getContractMetadata(newAddr);
    out.newAccountInitialized = meta.initializationStatus ?? meta.isContractInitialized;
    out.newAccountFpcBalance = (await fpc.methods.balance_of(newAddr).simulate({ from: newAddr })).result;
    out.aliceFpcBalance = (await fpc.methods.balance_of(alice).simulate({ from: alice })).result;
    out.creditEqualsAmountMinusDeclaredMaxFee = BigInt(out.newAccountFpcBalance) === d.amount - declaredMaxFee;
    out.newAccountFeeJuiceAfter = await getFeeJuiceBalance(newAddr, node);
    // the new account can now send an ordinary transaction paid from its FPC balance (pay_fee)
    const payFee = {
      getAsset: () => Promise.reject(new Error('n/a')), getFeePayer: () => Promise.resolve(fpc.address), getGasSettings: () => undefined,
      getExecutionPayload: async () => new ExecutionPayload([FunctionCall.from({ name: 'pay_fee', to: fpc.address, selector: await FunctionSelector.fromSignature('pay_fee()'),
        type: FunctionType.PRIVATE, hideMsgSender: false, isStatic: false, args: [] })], [], [], [], fpc.address),
    };
    out.cases['2b_follow_up_tx_paid_by_pay_fee'] = await attempt(async () => {
      const { mergeExecutionPayloads } = await import('@aztec-labs/stdlib/tx');
      const r = await wallet.sendTx(mergeExecutionPayloads([await payFee.getExecutionPayload(), ExecutionPayload.empty()]), { from: newAddr, fee: { gasSettings } });
      return r.receipt.status;
    });
  }
}
report(out);
process.exit(0);
