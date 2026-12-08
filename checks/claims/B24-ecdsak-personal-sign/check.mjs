// B24: does the stock EcdsaKAccount (v6.0.0) accept a browser wallet's personal_sign (EIP-191) signature?
// The contract verifies ecdsa_secp256k1 over sha256(outer_hash bytes). Three signers for the entrypoint's
// auth witness, all with the same secp256k1 key, each sending one empty transaction (SponsoredFPC pays):
//   stock      : the aztec.js EcdsaKAccountContract provider (barretenberg)       expect proven
//   viem-raw   : viem sign({ hash: sha256(outer_hash) })                            expect proven
//   eip191     : viem signMessage({ message: { raw: outer_hash } }) (personal_sign) expect rejected (control)
//   eip191-pre : viem sign over sha256 of the EIP-191 digest (what an adapted contract would need) expect rejected
// Part 2: EcdsaKEip191Account (contract/, the stock contract with keccak256 over the EIP-191 prefix) accepts
// personal_sign (expect proven) and rejects the stock signer (control).
import { Fr } from '@aztec-labs/aztec.js/fields';
import { ExecutionPayload, mergeExecutionPayloads } from '@aztec-labs/stdlib/tx';
import { AuthWitness } from '@aztec-labs/stdlib/auth-witness';
import { EcdsaKAccountContract } from '@aztec-labs/accounts/ecdsa';
import { sign, signMessage } from 'viem/accounts';
import { sha256, toHex, hashMessage } from 'viem';
import { randomBytes } from 'node:crypto';
import { setup, attempt, report, sponsored, load, CHECK_DIR } from './common.mjs';
import { AccountManager } from '@aztec-labs/aztec.js/wallet';
import { freshAccount } from './mine.mjs';

const { wallet } = await setup(0);
const pm = await sponsored(wallet);
const payer = await freshAccount(wallet);
const key = randomBytes(32);
const mgr = await wallet.createECDSAKAccount(Fr.random(), Fr.random(), key);
const A = mgr.address;
const out = { cases: {} };
out.cases['0_deploy_ecdsa_k_account'] = await attempt(async () => (await (await mgr.getDeployMethod()).send({ from: payer.from, fee: payer.fee })).receipt.status);

let mode = 'stock';
const r64 = hex => [...Buffer.from(hex.slice(2, 130), 'hex')]; // r || s, drop v
class SwitchableEcdsaK extends EcdsaKAccountContract {
  constructor(k) { super(k); this.k = k; }
  getAuthWitnessProvider(addr) {
    const stock = super.getAuthWitnessProvider(addr);
    const priv = toHex(this.k);
    return {
      createAuthWit: async messageHash => {
        const h = toHex(messageHash.toBuffer());
        if (mode === 'stock') return stock.createAuthWit(messageHash);
        if (mode === 'viem-raw') return new AuthWitness(messageHash, r64(await sign({ hash: sha256(h), privateKey: priv, to: 'hex' })));
        if (mode === 'eip191') return new AuthWitness(messageHash, r64(await signMessage({ message: { raw: h }, privateKey: priv })));
        if (mode === 'eip191-pre') return new AuthWitness(messageHash, r64(await sign({ hash: sha256(hashMessage({ raw: h })), privateKey: priv, to: 'hex' })));
        throw new Error('mode');
      },
    };
  }
}
const account = await new SwitchableEcdsaK(key).getAccount(await mgr.getCompleteAddress());
const origGet = wallet.getAccountFromAddress.bind(wallet);
wallet.getAccountFromAddress = async a => (a.equals(A) ? account : origGet(a));
const empty = async () => (await wallet.sendTx(mergeExecutionPayloads([await pm.getExecutionPayload(), ExecutionPayload.empty()]), { from: A })).receipt.status;
for (const m of ['stock', 'viem-raw', 'eip191', 'eip191-pre']) { mode = m; out.cases[`send_${m}`] = await attempt(empty); }

// Part 2: the EIP-191 variant
const variantArt = load(`${CHECK_DIR}/contract/target/ecdsa_k_eip191_account-EcdsaKEip191Account.json`);
class Eip191Variant extends SwitchableEcdsaK { getContractArtifact() { return Promise.resolve(variantArt); } }
const key2 = randomBytes(32), secret2 = Fr.random();
const v = new Eip191Variant(key2);
const mgr2 = await AccountManager.create(wallet, secret2, v, { salt: Fr.random() });
const A2 = mgr2.address;
await wallet.registerContract(mgr2.getInstance(), variantArt, secret2);
const signer2 = { key: key2 };
out.cases['v0_deploy_eip191_variant'] = await attempt(async () => (await (await mgr2.getDeployMethod()).send({ from: payer.from, fee: payer.fee })).receipt.status);
const account2 = await mgr2.getAccount();
const prevGet = wallet.getAccountFromAddress.bind(wallet);
wallet.getAccountFromAddress = async a => (a.equals(A2) ? account2 : prevGet(a));
const origRetrieve = wallet.walletDB.retrieveAccount.bind(wallet.walletDB);
wallet.walletDB.retrieveAccount = async a => (a.equals(A2) ? { type: 'ecdsasecp256k1' } : origRetrieve(a));
const origAccounts = wallet.getAccounts.bind(wallet);
wallet.getAccounts = async () => [...(await origAccounts()), { alias: 'eip191', item: A2 }];
const empty2 = async () => (await wallet.sendTx(mergeExecutionPayloads([await pm.getExecutionPayload(), ExecutionPayload.empty()]), { from: A2 })).receipt.status;
for (const m of ['eip191', 'stock']) { mode = m; out.cases[`v_send_${m}`] = await attempt(empty2); }
report(out);
process.exit(0);
