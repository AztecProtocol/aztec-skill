// B21: a signed transaction request from a SchnorrInitializerlessAccount, proven and sent by a second
// PXE that holds only the account's instance and signing public key (no privacy keys, no seed).
// Owner PXE: creates the account, signs a TxExecutionRequest (account.createTxExecutionRequest via the
// wallet) for Token.mint_to_public (the account is the token's admin), paid by the SponsoredFPC, and
// serialises it. Relay PXE: registers the class and instance (no keys), stores the public key with the
// account's utility `constructor(x, y)`, then pxe.proveTx + node.sendTx.
// Controls that must fail: a third PXE storing a wrong public key; a request whose auth witness was made
// for a different payload; a private transfer from the account's notes (needs its keys and notes).
import { ContractFunctionInteraction } from '@aztec-labs/aztec.js/contracts';
import { Fr, Fq } from '@aztec-labs/aztec.js/fields';
import { waitForTx } from '@aztec-labs/aztec.js/node';
import { TokenContract } from '@aztec-labs/noir-contracts.js/Token';
import { SchnorrInitializerlessAccountContract } from '@aztec-labs/accounts/schnorr';
import { ExecutionPayload, mergeExecutionPayloads, TxExecutionRequest } from '@aztec-labs/stdlib/tx';
import { Schnorr } from '@aztec-labs/foundation/crypto/schnorr';
import { setup, extraWallet, attempt, report, sponsored } from './common.mjs';
import { freshAccount } from './mine.mjs';

const { node, wallet: ownerW } = await setup(0);
const out = { cases: {} };
const signingKey = Fq.random();
const mgr = await ownerW.createSchnorrInitializerlessAccount(Fr.random(), Fr.random(), signingKey);
const A = mgr.address;
const instance = mgr.getInstance();
const artifact = await new SchnorrInitializerlessAccountContract(signingKey).getContractArtifact();
const pk = await new Schnorr().computePublicKey(signingKey);
const pm = await sponsored(ownerW);
const payer = await freshAccount(ownerW);
const X = (await freshAccount(ownerW)).from;

// Token with A as admin; A also gets a private balance for control 3
const { contract: token } = await TokenContract.deploy(ownerW, A, 'Test', 'TST', 18).send({ from: payer.from, fee: payer.fee });
await token.methods.mint_to_private(A, 100n).send({ from: A, fee: { paymentMethod: pm } });

// Owner signs requests without sending them
async function signedRequest(interaction) {
  const payload = mergeExecutionPayloads([await pm.getExecutionPayload(), await interaction.request()]);
  const feeOptions = await ownerW.completeFeeOptions({ from: A, feePayer: payload.feePayer });
  const req = await ownerW.createTxExecutionRequestFromPayloadAndFee(payload, A, feeOptions);
  return req.toBuffer().toString('hex'); // what is handed over
}
const req1 = await signedRequest(token.methods.mint_to_public(X, 50n));
const req2 = await signedRequest(token.methods.mint_to_public(X, 999n));
const req3 = await signedRequest(token.methods.transfer(X, 5n));

// Relay PXE: instance + public key only
async function relayPxe(pubKey) {
  const { wallet } = await extraWallet(node, []);
  await wallet.pxe.registerContractClass(artifact);
  await wallet.pxe.registerContract(instance);
  await sponsored(wallet); // registers the SponsoredFPC instance the request calls
  await wallet.registerContract(await node.getContract(token.address) ?? (await ownerW.pxe.getContractInstance(token.address)), TokenContract.artifact);
  const ctor = artifact.functions.find(f => f.name === 'constructor');
  const stored = await attempt(async () => { await new ContractFunctionInteraction(wallet, A, ctor, [pubKey.x, pubKey.y]).simulate({ from: A }); return 'stored'; });
  return { wallet, stored };
}
async function proveAndSend(wallet, hex) {
  await wallet.pxe.sync();
  const req = TxExecutionRequest.fromBuffer(Buffer.from(hex, 'hex'));
  const proven = await wallet.pxe.proveTx(req, { scopes: [A], senderForTags: A });
  const tx = await proven.toTx();
  await node.sendTx(tx);
  return (await waitForTx(node, tx.getTxHash())).status;
}
const relay = await relayPxe(pk);
out.relayStoredKey = relay.stored;
out.relayHasAccountKeys = (await relay.wallet.pxe.getRegisteredAccounts?.().catch(() => []))?.map(String);
out.cases['1_relay_proves_and_sends_signed_mint'] = await attempt(() => proveAndSend(relay.wallet, req1));
out.publicBalanceX = await attempt(async () => (await token.methods.balance_of_public(X).simulate({ from: payer.from })).result);

// Control 1: wrong public key
const wrong = await relayPxe(await new Schnorr().computePublicKey(Fq.random()));
out.cases['c1_control_wrong_public_key_capsule'] = wrong.stored;
// Control 2: request 2's payload with request 1's auth witnesses
out.cases['c2_control_witness_for_other_payload'] = await attempt(() => {
  const r1 = TxExecutionRequest.fromBuffer(Buffer.from(req1, 'hex'));
  const r2 = TxExecutionRequest.fromBuffer(Buffer.from(req2, 'hex'));
  const swapped = new TxExecutionRequest(r2.origin, r2.functionSelector, r2.firstCallArgsHash, r2.txContext, r2.argsOfCalls, r1.authWitnesses, r2.capsules, r2.salt);
  return proveAndSend(relay.wallet, swapped.toBuffer().toString('hex'));
});
// Control 3: a private transfer from A's notes
out.cases['c3_control_private_transfer_needs_account_keys'] = await attempt(() => proveAndSend(relay.wallet, req3));
report(out);
process.exit(0);
