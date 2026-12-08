// B15 on a local network: the app contract as PrivateFPC depositor with a fee cap in its sponsor
// function. The app (CappedSponsor, keyed, registered with its secret, never published) claims an
// L1 deposit bound to its own address into its PrivateFPC balance. Then alice sends transactions
// whose only fee call is app.sponsor(fpc) with fee payer the PrivateFPC.
// Cases: declared fee below the cap (expect it lands, the app's FPC balance drops by the declared
// fee); above the cap through sponsor (expect "fee above cap"); above the cap through
// sponsor_uncapped (control: lands, the pool pays whatever fee is declared).
import { Contract, getContractInstanceFromInstantiationParams } from '@aztec-labs/aztec.js/contracts';
import { Fr } from '@aztec-labs/aztec.js/fields';
import { AztecAddress } from '@aztec-labs/aztec.js/addresses';
import { FunctionCall, FunctionSelector, FunctionType } from '@aztec-labs/stdlib/abi';
import { ExecutionPayload } from '@aztec-labs/stdlib/tx';
import { Gas, GasFees, GasSettings } from '@aztec-labs/stdlib/gas';
import { deriveKeys } from '@aztec-labs/stdlib/keys';
import { ProtocolContractAddress } from '@aztec-labs/protocol-contracts';
import { poseidon2HashWithSeparator } from '@aztec-labs/foundation/crypto/sync';
import { computeSecretHash } from '@aztec-labs/stdlib/hash';
import { setup, load, attempt, report, produceBlock, bridgeFeeJuiceWithSecretHash, CHECK_DIR } from './common.mjs';

const DOM_SEP__FPC_BRIDGE_SECRET = 3952304070; // from the PrivateFPC source
const CAP = 50_000_000_000_000_000n; // the app's global CAP
const fpcArt = load(`${CHECK_DIR}/../_vendor/private-fee-juice/target/private_contract-PrivateFPC.json`);
const appArt = load(`${CHECK_DIR}/target/capped_sponsor-CappedSponsor.json`);
const { wallet, accounts: [alice], node } = await setup(1);
const fpc = await Contract.deploy(wallet, fpcArt, [], undefined, { salt: Fr.random(), universalDeploy: true }).register();

const appSecret = Fr.random();
const { publicKeys } = await deriveKeys(appSecret);
const appInstance = await getContractInstanceFromInstantiationParams(appArt, { salt: Fr.random(), publicKeys, deployer: AztecAddress.ZERO });
await wallet.registerContract(appInstance, appArt, appSecret);
const app = await Contract.at(appInstance.address, appArt, wallet);
const out = { app: String(app.address), fpc: String(fpc.address), cap: CAP, cases: {} };

// fund the app's PrivateFPC balance from L1
const salt = Fr.random();
const secret = poseidon2HashWithSeparator([salt, app.address], DOM_SEP__FPC_BRIDGE_SECRET);
const { amount, leafIndex } = await bridgeFeeJuiceWithSecretHash(node, fpc.address, await computeSecretHash(secret), () => produceBlock(wallet, alice));
const claimCall = FunctionCall.from({ name: 'claim', to: ProtocolContractAddress.FeeJuice, selector: await FunctionSelector.fromSignature('claim((Field),u128,Field,Field)'),
  type: FunctionType.PRIVATE, hideMsgSender: false, isStatic: false, args: [fpc.address.toField(), new Fr(amount), secret, leafIndex] });
const fundCall = await app.methods.fund(fpc.address, amount, salt, leafIndex).getFunctionCall();
out.cases['fund'] = await attempt(async () => (await wallet.sendTx(new ExecutionPayload([claimCall, fundCall], [], [], []), { from: alice, additionalScopes: [app.address] })).receipt.status);
const appBal = async () => BigInt((await fpc.methods.balance_of(app.address).simulate({ from: alice, additionalScopes: [app.address] })).result);
out.appFpcBalanceAfterFund = await appBal();

// gas settings that straddle the cap
const limits = new Gas(50_000, 1_000_000);
const minFees = await node.getCurrentMinFees();
const base = 50_000n * minFees.feePerDaGas + 1_000_000n * minFees.feePerL2Gas;
const lowMult = (CAP * 6n) / (10n * base);
const highMult = (CAP * 2n) / base + 1n;
const gs = m => GasSettings.from({ maxFeesPerGas: new GasFees(minFees.feePerDaGas * m, minFees.feePerL2Gas * m), maxPriorityFeesPerGas: GasFees.empty(), gasLimits: limits, teardownGasLimits: new Gas(0, 0) });
const declared = m => base * m;
Object.assign(out, { minFees: { da: minFees.feePerDaGas, l2: minFees.feePerL2Gas }, lowMult, highMult, declaredLow: declared(lowMult), declaredHigh: declared(highMult) });

const sponsored = async (method, m) => {
  const call = await app.methods[method](fpc.address).getFunctionCall();
  const before = await appBal();
  const r = await wallet.sendTx(new ExecutionPayload([call], [], [], [], fpc.address), { from: alice, fee: { gasSettings: gs(m) }, additionalScopes: [app.address] });
  const after = await appBal();
  return { status: r.receipt.status, transactionFee: r.receipt.transactionFee, poolCharged: before - after };
};
out.cases['below_cap_sponsor'] = await attempt(() => sponsored('sponsor', lowMult));
out.cases['above_cap_sponsor'] = await attempt(() => sponsored('sponsor', highMult));
out.cases['above_cap_uncapped_control'] = await attempt(() => sponsored('sponsor_uncapped', highMult));
report(out);
process.exit(0);
