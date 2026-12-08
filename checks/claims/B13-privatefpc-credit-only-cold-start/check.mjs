// B13: does a transaction made only of the PrivateFPC cold-start fee calls (FeeJuice.claim then
// PrivateFPC.mint_and_pay_fee, as PrivateMintAndPayFeePaymentMethod builds them), with no app
// call, land with the PrivateFPC as fee payer and credit amount minus the max fee?
// The claimer is a fresh initializerless Schnorr account that holds no Fee Juice at all.
// Cases:
//   1. control: bob sends the same fee calls for the claimer's deposit: expect failure (claimer binding).
//   2. the claimer sends an empty-app transaction paid this way: expect it lands.
//      Checks: claimer Fee Juice stays 0; FPC public Fee Juice = amount - receipt fee;
//      claimer's FPC balance = amount - gasLimits * maxFeesPerGas (the declared max fee).
//   3. control: replay of the same fee calls: expect failure (FPC nullifier already emitted).
import { Contract } from '@aztec-labs/aztec.js/contracts';
import { Fr, Fq } from '@aztec-labs/aztec.js/fields';
import { FunctionCall, FunctionSelector, FunctionType } from '@aztec-labs/stdlib/abi';
import { ExecutionPayload } from '@aztec-labs/stdlib/tx';
import { Gas, GasFees, GasSettings } from '@aztec-labs/stdlib/gas';
import { ProtocolContractAddress } from '@aztec-labs/protocol-contracts';
import { poseidon2HashWithSeparator } from '@aztec-labs/foundation/crypto/sync';
import { computeSecretHash } from '@aztec-labs/stdlib/hash';
import { getFeeJuiceBalance } from '@aztec-labs/aztec.js/utils';
import { setup, load, attempt, report, produceBlock, bridgeFeeJuiceWithSecretHash, CHECK_DIR } from './common.mjs';

const DOM_SEP__FPC_BRIDGE_SECRET = 3952304070; // from the PrivateFPC source
const art = load(`${CHECK_DIR}/../_vendor/private-fee-juice/target/private_contract-PrivateFPC.json`);
const { wallet, accounts, node } = await setup(2);
const [alice, bob] = accounts;
const fpc = await Contract.deploy(wallet, art, [], undefined, { salt: Fr.random(), universalDeploy: true }).register();

// the two fee calls, copied from PrivateMintAndPayFeePaymentMethod.getExecutionPayload (feePayer = FPC)
async function coldStartPayload(amount, secret, salt, leafIndex) {
  return new ExecutionPayload([
    FunctionCall.from({ name: 'claim', to: ProtocolContractAddress.FeeJuice, selector: await FunctionSelector.fromSignature('claim((Field),u128,Field,Field)'),
      type: FunctionType.PRIVATE, hideMsgSender: false, isStatic: false, args: [fpc.address.toField(), new Fr(amount), secret, leafIndex] }),
    FunctionCall.from({ name: 'mint_and_pay_fee', to: fpc.address, selector: await FunctionSelector.fromSignature('mint_and_pay_fee(u128,Field,Field)'),
      type: FunctionType.PRIVATE, hideMsgSender: false, isStatic: false, args: [new Fr(amount), salt, leafIndex] }),
  ], [], [], [], fpc.address);
}

const claimerMgr = await wallet.createSchnorrInitializerlessAccount(Fr.random(), Fr.random(), Fq.random(), 'claimer');
const claimer = claimerMgr.address;
const out = { claimer: String(claimer), fpc: String(fpc.address), cases: {} };
out.claimerFeeJuiceBefore = await getFeeJuiceBalance(claimer, node);

const salt = Fr.random();
const secret = poseidon2HashWithSeparator([salt, claimer], DOM_SEP__FPC_BRIDGE_SECRET);
const { amount, leafIndex } = await bridgeFeeJuiceWithSecretHash(node, fpc.address, await computeSecretHash(secret), () => produceBlock(wallet, alice));
out.amount = amount;

// explicit gas settings, so the expected credit can be computed: 2x current min fees, fixed limits
const minFees = await node.getCurrentMinFees();
const maxFeesPerGas = new GasFees(minFees.feePerDaGas * 2n, minFees.feePerL2Gas * 2n);
const gasSettings = GasSettings.from({ maxFeesPerGas, maxPriorityFeesPerGas: GasFees.empty(), gasLimits: new Gas(50_000, 1_000_000), teardownGasLimits: new Gas(0, 0) });
const declaredMaxFee = BigInt(gasSettings.gasLimits.daGas) * maxFeesPerGas.feePerDaGas + BigInt(gasSettings.gasLimits.l2Gas) * maxFeesPerGas.feePerL2Gas;
out.declaredMaxFee = declaredMaxFee;

out.cases['1_control_wrong_sender_bob'] = await attempt(async () => (await wallet.sendTx(await coldStartPayload(amount, secret, salt, leafIndex), { from: bob, fee: { gasSettings } })).receipt.status);

out.cases['2_empty_app_cold_start'] = await attempt(async () => {
  const r = await wallet.sendTx(await coldStartPayload(amount, secret, salt, leafIndex), { from: claimer, fee: { gasSettings } });
  return { status: r.receipt.status, transactionFee: r.receipt.transactionFee, txHash: String(r.receipt.txHash) };
});
if (out.cases['2_empty_app_cold_start'].ok) {
  const fee = out.cases['2_empty_app_cold_start'].value.transactionFee;
  out.claimerFeeJuiceAfter = await getFeeJuiceBalance(claimer, node);
  out.fpcPublicFeeJuiceAfter = await getFeeJuiceBalance(fpc.address, node);
  out.fpcPublicFeeJuiceEqualsAmountMinusFee = out.fpcPublicFeeJuiceAfter === amount - fee;
  const bal = (await fpc.methods.balance_of(claimer).simulate({ from: claimer })).result;
  out.claimerFpcBalance = bal;
  out.claimerFpcBalanceEqualsAmountMinusDeclaredMaxFee = BigInt(bal) === amount - declaredMaxFee;
  const txEffect = await node.getTxEffect(out.cases['2_empty_app_cold_start'].value.txHash ? (await import('@aztec-labs/aztec.js/tx')).TxHash.fromString(out.cases['2_empty_app_cold_start'].value.txHash) : undefined);
  out.txEffectTransactionFee = txEffect?.data?.transactionFee;
}
out.cases['3_control_replay'] = await attempt(async () => (await wallet.sendTx(await coldStartPayload(amount, secret, salt, leafIndex), { from: claimer, fee: { gasSettings } })).receipt.status);
report(out);
process.exit(0);
