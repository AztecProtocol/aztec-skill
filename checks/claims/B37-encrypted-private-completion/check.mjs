import assert from 'node:assert/strict';
import { Contract } from '@aztec-labs/aztec.js/contracts';
import { Fr } from '@aztec-labs/aztec.js/fields';
import { MAX_NOTE_HASHES_PER_TX } from '@aztec-labs/constants';
import { Grumpkin } from '@aztec-labs/foundation/crypto/grumpkin';
import { poseidon2HashWithSeparator, poseidon2Permutation } from '@aztec-labs/foundation/crypto/sync';
import { GrumpkinScalar, Point } from '@aztec-labs/foundation/curves/grumpkin';
import {
  computeNoteHashNonce, computeSiloedPrivateLogFirstField, computeUniqueNoteHash, siloNoteHash, siloNullifier,
} from '@aztec-labs/stdlib/hash';
import { SiloedTag } from '@aztec-labs/stdlib/logs';
import { EmbeddedWallet } from '@aztec-labs/wallets/embedded';
import { CHECK_DIR, load, setup, sponsored } from './common.mjs';

// Match the separators in contract/src/main.nr.
const PARTIAL = 0x42333701;
const COMPLETED = 0x42333703;
const COMPLETION_TAG = 0x42333704;
const PAYMENT_NOTE = 0x42333705;

// v6 poseidon2_encrypt for a single full block (three fields), with nonce zero.
async function decrypt(payload, requestSecret) {
  assert.equal(payload.length, 6);
  const [senderX, senderY, c0, c1, c2, mac] = payload;
  const senderKey = new Point(senderX, senderY, false);
  const shared = await Grumpkin.mul(senderKey, requestSecret);
  const state = poseidon2Permutation([Fr.ZERO, shared.x, shared.y, new Fr(3n << 128n)]);
  const integrity = poseidon2Permutation([state[0], c0, c1, c2])[1];
  assert(integrity.equals(mac), 'completion ciphertext authentication failed');
  return [c0.sub(state[1]), c1.sub(state[2]), c2.sub(state[3])];
}

async function findPayment(node, contractAddress, request, requestSecret) {
  const rawTag = poseidon2HashWithSeparator([request.commitment], COMPLETION_TAG);
  const tag = new SiloedTag(await computeSiloedPrivateLogFirstField(contractAddress, rawTag));
  const [logs] = await node.getPrivateLogsByTags({ tags: [tag], includeEffects: true });
  assert.equal(logs.length, 1, 'expected one completion log');
  const [{ logData, nullifiers, noteHashes, txHash }] = logs;
  await assert.rejects(decrypt(logData.slice(1), GrumpkinScalar.random()), /authentication failed/);
  const [amount, salt, commitment] = await decrypt(logData.slice(1), requestSecret);
  assert(commitment.equals(request.commitment), 'completion uses the wrong request');

  const innerHash = poseidon2HashWithSeparator([commitment, amount, salt], PAYMENT_NOTE);
  const siloedHash = await siloNoteHash(contractAddress, innerHash);
  // v6 note nonce indices may differ from positions in the mined note hash array.
  const candidates = await Promise.all(Array.from({ length: MAX_NOTE_HASHES_PER_TX }, async (_, index) => {
    const nonce = await computeNoteHashNonce(nullifiers[0], index);
    return { nonce, hash: await computeUniqueNoteHash(nonce, siloedHash) };
  }));
  const matches = candidates.filter(({ hash }) => noteHashes.some(noteHash => noteHash.equals(hash)));
  assert.equal(matches.length, 1, 'decrypted preimage must match exactly one mined note');
  return { amount: amount.toBigInt(), salt, nonce: matches[0].nonce, txHash };
}

function plaintextHits(bytes, field, otherEncodings = []) {
  const encodings = [field.toBuffer(), Buffer.from(field.toBuffer()).reverse(), ...otherEncodings];
  return encodings.filter(encoding => bytes.includes(encoding)).length;
}

function scanCompletion(effect, amount, payee) {
  assert.equal(effect.noteHashes.length, 2, 'expected payer change and payment note');
  assert(effect.privateLogs.length >= 1);
  assert.equal(effect.publicLogs.length, 0);
  assert.equal(effect.contractClassLogs.length, 0);
  assert.equal(effect.l2ToL1Msgs.length, 0);

  const allBytes = effect.toBuffer();
  const blob = effect.toBlobFields();
  const blobBytes = Buffer.concat(blob.map(field => field.toBuffer()));
  const amountField = new Fr(amount);
  const amountU128 = amountField.toBuffer().subarray(16);
  const extraEncodings = [amountU128, Buffer.from(amountU128).reverse(), Buffer.from(amount.toString())];
  const payeeField = payee.toField();
  const encodings = [allBytes, blobBytes];
  const amountHits = encodings.reduce((sum, bytes) => sum + plaintextHits(bytes, amountField, extraEncodings), 0);
  const payeeHits = encodings.reduce((sum, bytes) => sum + plaintextHits(bytes, payeeField), 0);
  const positiveControl = Buffer.concat([allBytes, amountU128, payeeField.toBuffer()]);
  assert(plaintextHits(positiveControl, amountField, extraEncodings) > 0);
  assert(plaintextHits(positiveControl, payeeField) > 0);
  assert.equal(amountHits, 0);
  assert.equal(payeeHits, 0);

  console.log(
    `B37 effects noteHashes=${effect.noteHashes.length} nullifiers=${effect.nullifiers.length} ` +
    `privateLogFields=${effect.privateLogs.map(log => log.emittedLength).join(',')} publicLogs=${effect.publicLogs.length} ` +
    `contractClassLogs=${effect.contractClassLogs.length} l2ToL1Msgs=${effect.l2ToL1Msgs.length} ` +
    `publicDataWrites=${effect.publicDataWrites.length}`,
  );
  console.log(
    `B37 plaintext scan effectBytes=${allBytes.length} blobFields=${blob.length} ` +
    `amountHits=${amountHits} payeeAddressHits=${payeeHits} positiveControl=passed`,
  );
}

const artifact = load(`${CHECK_DIR}/contract/target/encrypted_completion-EncryptedCompletion.json`);
const { node, wallet: payerWallet, accounts: [payer] } = await setup(1);
const payeeWallet = await EmbeddedWallet.create(node, { ephemeral: true, pxe: { proverEnabled: false } });
const { address: payee } = await payeeWallet.createSchnorrInitializerlessAccount(
  Fr.random(), Fr.random(), GrumpkinScalar.random(),
);
const payeeFee = { paymentMethod: await sponsored(payeeWallet) };
const amount = 0x123456789abcdef0123456789abcden;
const startingBalance = 1n << 127n;
const { contract: payerContract } = await Contract.deploy(payerWallet, artifact, [startingBalance], 'fund')
  .send({ from: payer });
const contractAddress = payerContract.address;
await payeeWallet.registerContract(await node.getContract(contractAddress), artifact);
const payeeContract = await Contract.at(contractAddress, artifact, payeeWallet);
const balance = async (contract, owner) => (await contract.methods.balance(owner).simulate({ from: owner })).result;
assert.equal(await balance(payerContract, payer), startingBalance);
assert.equal(await balance(payeeContract, payee), 0n);

const requestRandomness = Fr.random();
const requestSecret = GrumpkinScalar.random();
const requestKey = await Grumpkin.mul(Grumpkin.generator, requestSecret);
const request = {
  commitment: poseidon2HashWithSeparator([payee.toField(), requestRandomness], PARTIAL),
  requestKey: requestKey.toNoirStruct(),
};
const { receipt: created } = await payeeContract.methods.create_request(payer, requestRandomness, request.requestKey)
  .send({ from: payee, fee: payeeFee });
const { data: creationEffect } = await node.getTxEffect(created.txHash);
assert.equal(plaintextHits(creationEffect.toBuffer(), payee.toField()), 0);
assert.equal(creationEffect.noteHashes.length, 0);
assert.equal(creationEffect.privateLogs.length, 0);
assert.equal(creationEffect.publicLogs.length, 0);
console.log(`B37 request settled block=${created.blockNumber} privateLogs=0 publicLogs=0 noteHashes=0 payeeAddressHits=0`);

// The simulated offchain handoff carries exactly the commitment and independent one-time public key.
const payerRequest = JSON.parse(JSON.stringify(request));
const complete = paymentAmount => payerContract.methods.complete(
  payerRequest.commitment, payerRequest.requestKey, paymentAmount,
).send({ from: payer });
const { receipt: completed } = await complete(amount);
assert(completed.blockNumber > created.blockNumber);
const { data: effect } = await node.getTxEffect(completed.txHash);
const completionNullifier = await siloNullifier(
  contractAddress, poseidon2HashWithSeparator([request.commitment], COMPLETED),
);
assert(effect.nullifiers.some(nullifier => nullifier.equals(completionNullifier)));
const debitedBalance = await balance(payerContract, payer);
assert.equal(debitedBalance, startingBalance - amount);
console.log(`B37 completion settled block=${completed.blockNumber} payerDebited=true completionNullifier=true`);
scanCompletion(effect, amount, payee);

const payment = await findPayment(node, contractAddress, request, requestSecret);
assert(payment.txHash.equals(completed.txHash));
assert.equal(payment.amount, amount);
console.log('B37 payee discovery tagMatch=true wrongKeyRejected=true decryptedAmount=true minedNoteMatch=true');

const spend = () => payeeContract.methods.spend(requestRandomness, payment.amount, payment.salt, payment.nonce)
  .send({ from: payee, fee: payeeFee });
const { receipt: spent } = await spend();
assert(spent.blockNumber > completed.blockNumber);
assert.equal(await balance(payeeContract, payee), amount);
console.log(`B37 payee spend settled block=${spent.blockNumber} creditedPrivateBalance=true`);

const existingNullifier = { message: 'Invalid tx: Existing nullifier' };
await assert.rejects(complete(amount + 1n), existingNullifier);
assert.equal(await balance(payerContract, payer), debitedBalance);
assert.equal(await balance(payeeContract, payee), amount);
console.log(`B37 double completion rejected balancesUnchanged=true error=${existingNullifier.message}`);

await assert.rejects(spend(), existingNullifier);
assert.equal(await balance(payeeContract, payee), amount);
console.log('B37 double spend rejected payeeBalanceUnchanged=true');
console.log('B37 PASS');
process.exit(0);
