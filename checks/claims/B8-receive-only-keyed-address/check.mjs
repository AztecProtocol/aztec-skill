// B8: a receive-only keyed address per request. The payee derives a fresh keyed, initializerless
// ReceiveEscrow instance from a secret, registers it in its own PXE with
// registerContract(instance, artifact, secret), and hands out only the address. The payer (another
// PXE, no escrow keys, no hook, so the v6.0.0 default non-interactive handshake is used) makes an
// ordinary private Token.transfer to it. Does the payee's PXE find the deposit and can it sweep it?
// Controls: the payer's PXE and a third PXE that registered the escrow without its secret must not
// see the escrow's balance; a sweep attempted from the third PXE must fail.
import { Contract } from '@aztec-labs/aztec.js/contracts';
import { Fr } from '@aztec-labs/aztec.js/fields';
import { TokenContract } from '@aztec-labs/noir-contracts.js/Token';
import { getContractInstanceFromInstantiationParams } from '@aztec-labs/stdlib/contract';
import { deriveKeys } from '@aztec-labs/stdlib/keys';
import { AztecAddress } from '@aztec-labs/stdlib/aztec-address';
import { poseidon2Hash } from '@aztec-labs/foundation/crypto/sync';
import { setup, extraWallet, load, attempt, report, CHECK_DIR } from './common.mjs';

const escrowArt = load(`${CHECK_DIR}/contract/target/receive_escrow-ReceiveEscrow.json`);
const { node, wallet: payerWallet, accounts: [alice] } = await setup(1); // payer PXE: alice only
const { wallet: payeeWallet, accounts: [bob] } = await extraWallet(node, [1]); // payee PXE: bob only
const { wallet: otherWallet, accounts: [carol] } = await extraWallet(node, [2]); // unrelated PXE

const out = { cases: {} };
// payer side: a token with a private balance for alice
const { contract: token } = await TokenContract.deploy(payerWallet, alice, 'Test', 'TST', 18).send({ from: alice });
await token.methods.mint_to_private(alice, 1000n).send({ from: alice });
const tokenInstance = await node.getContract(token.address);
await payeeWallet.registerContract(tokenInstance, TokenContract.artifact);
await otherWallet.registerContract(tokenInstance, TokenContract.artifact);

// payee side: derive the escrow from a wallet secret and a request index, register it with its secret
const walletSecret = Fr.random();
const requestIndex = 7n;
const escrowSecret = poseidon2Hash([walletSecret, new Fr(requestIndex)]);
const { publicKeys } = await deriveKeys(escrowSecret);
const escrowInstance = await getContractInstanceFromInstantiationParams(escrowArt, { salt: new Fr(requestIndex), publicKeys, deployer: AztecAddress.ZERO });
const escrowAddr = escrowInstance.address;
out.escrow = String(escrowAddr);
out.cases['register_with_secret'] = await attempt(() => payeeWallet.registerContract(escrowInstance, escrowArt, escrowSecret));
await otherWallet.registerContract(escrowInstance, escrowArt); // control: no secret

// payer: ordinary private transfer to the address it was handed (no escrow registered on its side)
// Evidence that the first transfer opened a non-interactive handshake: compare its private logs and
// nullifiers with a second transfer to the same address (which reuses the registered handshake).
const effectCounts = async txHash => { const e = (await node.getTxEffect(txHash)).data; return { privateLogs: e.privateLogs.length, nullifiers: e.nullifiers.length, noteHashes: e.noteHashes.length }; };
out.cases['payer_transfer_to_escrow'] = await attempt(async () => { const r = (await token.methods.transfer(escrowAddr, 20n).send({ from: alice })).receipt; return { status: r.status, effects: await effectCounts(r.txHash) }; });
out.cases['payer_second_transfer_to_escrow'] = await attempt(async () => { const r = (await token.methods.transfer(escrowAddr, 5n).send({ from: alice })).receipt; return { status: r.status, effects: await effectCounts(r.txHash) }; });

const tokenAsPayee = await TokenContract.at(token.address, payeeWallet);
const tokenAsOther = await TokenContract.at(token.address, otherWallet);
const bal = async (t, from, scopes) => (await t.methods.balance_of_private(escrowAddr).simulate({ from, additionalScopes: scopes })).result;
out.cases['payee_sees_escrow_balance'] = await attempt(() => bal(tokenAsPayee, bob, [escrowAddr]));
out.cases['payer_sees_escrow_balance_control'] = await attempt(() => bal(token, alice, [escrowAddr]));
out.cases['other_pxe_without_secret_control'] = await attempt(() => bal(tokenAsOther, carol, [escrowAddr]));

// sweep: the payee's PXE spends the escrow's note into bob's account
const escrowAsPayee = await Contract.at(escrowAddr, escrowArt, payeeWallet);
const escrowAsOther = await Contract.at(escrowAddr, escrowArt, otherWallet);
out.cases['other_pxe_sweep_control'] = await attempt(async () => (await escrowAsOther.methods.sweep(token.address, 25n, carol).send({ from: carol, additionalScopes: [escrowAddr] })).receipt.status);
out.bobBefore = (await tokenAsPayee.methods.balance_of_private(bob).simulate({ from: bob })).result;
out.cases['payee_sweep'] = await attempt(async () => (await escrowAsPayee.methods.sweep(token.address, 25n, bob).send({ from: bob, additionalScopes: [escrowAddr] })).receipt.status);
out.bobAfter = (await tokenAsPayee.methods.balance_of_private(bob).simulate({ from: bob })).result;
out.escrowAfter = await attempt(() => bal(tokenAsPayee, bob, [escrowAddr]));
report(out);
process.exit(0);
