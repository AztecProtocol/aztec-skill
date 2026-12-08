// B10: a pre-proven private transfer handed to the payee.
// The payer's wallet proves an ordinary private Token.transfer (wallet.sendTx with the node's sendTx
// intercepted, so the proven Tx is captured, not sent), serialises it to a file, and a separate
// process (submit.mjs) submits it later through node.sendTx.
// Cases:
//   1. prove P1, let blocks pass, submit from another process: expect it lands and the payee sees it.
//   2. control: submit P1 again: expect rejection.
//   3. control (expiry): P2 = [ExpiryCap.cap(600), transfer] from a second payer; warp 700 s; submit: expect rejection.
//      P2b, the same shape from a third payer, submitted before the warp: expect it lands.
//   4. control (fee rise): P4 proven with maxFeesPerGas at half the current minimum (standing in for a
//      fee rise after proving): expect rejection at submission.
//   5. control (payer spends first): prove P3, then the payer makes another transfer from the same
//      account; submit P3: expect rejection (its input note is already nullified).
// Note: warps L2 time by 700 s on the shared network.
import { writeFileSync, mkdtempSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { Contract, BatchCall, NO_WAIT, getContractInstanceFromInstantiationParams } from '@aztec-labs/aztec.js/contracts';
import { Fr } from '@aztec-labs/aztec.js/fields';
import { GasFees } from '@aztec-labs/stdlib/gas';
import { TokenContract } from '@aztec-labs/noir-contracts.js/Token';
import { setup, extraWallet, load, attempt, report, warpAndSettle, CHECK_DIR } from './common.mjs';
import { freshAccount } from './mine.mjs';

const capArt = load(`${CHECK_DIR}/contract/target/expiry_cap-ExpiryCap.json`);
const { node, wallet: payerW } = await setup(0);
const { wallet: payeeW } = await extraWallet(node, []);
const A = await freshAccount(payerW), A2 = await freshAccount(payerW), A3 = await freshAccount(payerW);
const B = await freshAccount(payeeW);
const out = { cases: {} };
const dir = mkdtempSync(join(tmpdir(), 'b10-'));
const submitScript = fileURLToPath(new URL('./submit.mjs', import.meta.url));

const { contract: token } = await TokenContract.deploy(payerW, A.from, 'Test', 'TST', 18).send({ from: A.from, fee: A.fee });
for (const p of [A, A2, A3]) await token.methods.mint_to_private(p.from, 1000n).send({ from: A.from, fee: A.fee });
await payeeW.registerContract(await node.getContract(token.address), TokenContract.artifact);
const tokenB = await TokenContract.at(token.address, payeeW);
const capInstance = await getContractInstanceFromInstantiationParams(capArt, { salt: Fr.random() });
await payerW.registerContract(capInstance, capArt); // never published: private-only helper
const cap = await Contract.at(capInstance.address, capArt, payerW);

// Prove without sending: capture the Tx at node.sendTx.
async function proveOnly(interaction, opts) {
  const orig = node.sendTx;
  let captured;
  node.sendTx = async tx => { captured = tx; };
  try { await interaction.send({ ...opts, wait: NO_WAIT }); } finally { node.sendTx = orig; }
  const file = join(dir, `${captured.getTxHash()}.hex`);
  writeFileSync(file, captured.toBuffer().toString('hex'));
  const anchor = captured.data.constants.anchorBlockHeader.globalVariables.timestamp;
  return { file, txHash: String(captured.getTxHash()), anchorTimestamp: anchor, expiryOffset: captured.data.expirationTimestamp - anchor, maxFeesPerGas: captured.data.constants.txContext.gasSettings.maxFeesPerGas.toInspect?.() ?? String(captured.data.constants.txContext.gasSettings.maxFeesPerGas) };
}
const submit = p => JSON.parse(execFileSync(process.execPath, [submitScript, p.file], { encoding: 'utf8', cwd: fileURLToPath(new URL('.', import.meta.url)) }).trim().split('\n').pop());
const balB = async () => (await tokenB.methods.balance_of_private(B.from).simulate({ from: B.from })).result;
const balA = async () => (await token.methods.balance_of_private(A.from).simulate({ from: A.from })).result;

// 1. prove P1, let blocks pass, submit from another process
const P1 = await proveOnly(token.methods.transfer(B.from, 10n), { from: A.from, fee: A.fee });
out.P1 = P1;
out.payerBalanceAfterProvingP1 = await balA();
for (let i = 0; i < 3; i++) await A2.block();
out.blockBeforeSubmit = await node.getBlockNumber();
out.cases['1_submit_P1_later_from_other_process'] = submit(P1);
out.payeeBalanceAfterP1 = await attempt(balB);
out.cases['2_control_submit_P1_again'] = submit(P1);

// 4. fee rise stand-in: prove with maxFeesPerGas below the current minimum
const min = await node.getCurrentMinFees();
out.currentMinFees = { da: min.feePerDaGas, l2: min.feePerL2Gas };
const P4 = await attempt(() => proveOnly(token.methods.transfer(B.from, 3n), { from: A.from, fee: { ...A.fee, gasSettings: { maxFeesPerGas: new GasFees(min.feePerDaGas, min.feePerL2Gas / 2n) } } }));
out.P4 = P4;
if (P4.ok) out.cases['4_control_fee_below_current_minimum'] = submit(P4.value);

// 5. payer spends from the same account before the payee submits
const P3 = await proveOnly(token.methods.transfer(B.from, 7n), { from: A.from, fee: A.fee });
out.payerBalanceAfterProvingP3 = await balA();
out.payerSpendsFirst = await attempt(async () => (await token.methods.transfer(B.from, 1n).send({ from: A.from, fee: A.fee })).receipt.status);
out.cases['5_control_submit_P3_after_payer_spent'] = submit(P3);

// 3. expiry: P2 (cap 600 s) from A2, P2b the same from A3 submitted at once
const P2 = await proveOnly(new BatchCall(payerW, [cap.methods.cap(600n), token.methods.transfer(B.from, 5n)]), { from: A2.from, fee: A2.fee });
const P2b = await proveOnly(new BatchCall(payerW, [cap.methods.cap(600n), token.methods.transfer(B.from, 4n)]), { from: A3.from, fee: A3.fee });
out.P2 = P2; out.P2b = P2b;
out.cases['3b_submit_P2b_before_expiry'] = submit(P2b);
out.warp = await warpAndSettle(payerW, A.from, 700);
await A.block();
out.latestTimestampAfterWarp = (await node.getBlockData('latest')).header.globalVariables.timestamp;
out.cases['3_control_submit_P2_after_expiry'] = submit(P2);
out.payeeBalanceEnd = await attempt(balB);
report(out);
process.exit(0);
