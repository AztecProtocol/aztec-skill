// B17: one operator deploys a vault (aztec-standards' Vault, or the VaultLinkStub stand-in) and its shares Token (both bound to the operator
// as deployer) and links them in one BatchCall: publish both instances, run both public
// constructors, call vault.set_shares_token. No deployer contract.
// Artifacts: AztecProtocol/aztec-standards tag v6.0.0, compiled with aztec 6.0.0 (see README).
// Cases:
//   A. operator pays through the SponsoredFPC: the five calls plus the FPC's call in one BatchCall.
//   B. operator pays from its own Fee Juice (prefunded test account index 1): the five calls in one BatchCall.
//   C. sponsored operator, the same work split over two transactions.
// Classes are published first, one per transaction (MAX_CONTRACT_CLASS_LOGS_PER_TX is 1).
// Controls that must fail: set_shares_token a second time; set_shares_token from another account.
import { Contract, BatchCall, getContractInstanceFromInstantiationParams, getContractClassFromArtifact } from '@aztec-labs/aztec.js/contracts';
import { publishContractClass, publishInstance } from '@aztec-labs/aztec.js/deployment';
import { Fr } from '@aztec-labs/aztec.js/fields';
import { AztecAddress } from '@aztec-labs/stdlib/aztec-address';
import { setup, extraWallet, load, attempt, report, CHECK_DIR } from './common.mjs';
import { freshAccount } from './mine.mjs';

const T = process.env.AZTEC_STANDARDS_TARGET;
if (!T) throw new Error('set AZTEC_STANDARDS_TARGET to the target/ directory of an aztec-standards v6.0.0 build (see README.md)');
const realVaultArt = load(`${T}/vault_contract-Vault.json`);
// The real Vault class does not fit one transaction's DA gas on a default local network (case 0a), so the
// linking cases use VaultLinkStub (same constructor, set_shares_token and shares()).
const vaultArt = load(`${CHECK_DIR}/contract/target/vault_link_stub-VaultLinkStub.json`);
const tokenArt = load(`${T}/token_contract-Token.json`);
const { node, wallet } = await setup(0);
const S = await freshAccount(wallet);
const out = { cases: {} };

// Classes, one per transaction
const publishClass = async art => (await wallet.getContractClassMetadata((await getContractClassFromArtifact(art)).id)).isContractClassPubliclyRegistered
  ? 'already published' : (await (await publishContractClass(wallet, art)).send({ from: S.from, fee: S.fee })).receipt.status;
out.cases['0a_publish_real_vault_class'] = await attempt(() => publishClass(realVaultArt));
out.nodeTxsLimits = (await node.getNodeInfo()).txsLimits;
out.cases['0b_publish_token_class'] = await attempt(() => publishClass(tokenArt));
out.cases['0c_publish_stub_vault_class'] = await attempt(() => publishClass(vaultArt));

async function plan(w, operator) {
  const salt = Fr.random();
  const vaultInst = await getContractInstanceFromInstantiationParams(vaultArt, { constructorArtifact: 'constructor', constructorArgs: [operator, 1n], salt, deployer: operator });
  const tokenInst = await getContractInstanceFromInstantiationParams(tokenArt, { constructorArtifact: 'constructor_with_minter', constructorArgs: ['Vault Shares', 'VSH', 18, vaultInst.address, AztecAddress.ZERO], salt, deployer: operator });
  await w.registerContract(vaultInst, vaultArt);
  await w.registerContract(tokenInst, tokenArt);
  const vault = Contract.at(vaultInst.address, vaultArt, w), token = Contract.at(tokenInst.address, tokenArt, w);
  const calls = [
    publishInstance(w, vaultInst), publishInstance(w, tokenInst),
    vault.methods.constructor(operator, 1n),
    token.methods.constructor_with_minter('Vault Shares', 'VSH', 18, vaultInst.address, AztecAddress.ZERO),
    vault.methods.set_shares_token(tokenInst.address),
  ];
  return { vault, token, calls, vaultInst, tokenInst };
}
const state = async (p, from) => ({
  vaultPublished: !!(await node.getContract(p.vaultInst.address)), tokenPublished: !!(await node.getContract(p.tokenInst.address)),
  vaultShares: String((await p.vault.methods.shares().simulate({ from })).result),
  tokenMinter: String((await p.token.methods.get_minter().simulate({ from })).result),
  expectToken: String(p.tokenInst.address), expectVault: String(p.vaultInst.address),
});

// A. sponsored, one batch of five calls plus the FPC call
const pA = await plan(wallet, S.from);
out.cases['A_sponsored_one_batch'] = await attempt(async () => (await new BatchCall(wallet, pA.calls).send({ from: S.from, fee: S.fee })).receipt.status);

// B. Fee Juice operator (index 1), one batch of five calls
const { wallet: wB, accounts: [opB] } = await extraWallet(node, [1]);
const pB = await plan(wB, opB);
out.cases['B_fee_juice_one_batch'] = await attempt(async () => {
  const r = (await new BatchCall(wB, pB.calls).send({ from: opB })).receipt;
  const e = (await node.getTxEffect(r.txHash)).data;
  return { status: r.status, nullifiers: e.nullifiers.length, publicDataWrites: e.publicDataWrites.length };
});
out.stateB = await attempt(() => state(pB, opB));
out.cases['B_control_set_shares_again'] = await attempt(async () => (await pB.vault.methods.set_shares_token(pB.tokenInst.address).send({ from: opB })).receipt.status);
const other = await freshAccount(wB);
out.cases['B_control_set_shares_from_other_account'] = await attempt(async () => (await Contract.at(pB.vaultInst.address, vaultArt, wB).methods.set_shares_token(pB.tokenInst.address).send({ from: other.from, fee: other.fee })).receipt.status);

// C. sponsored, two transactions: [publish vault, publish token, vault constructor] then [token constructor, link]
const pC = await plan(wallet, S.from);
out.cases['C1_sponsored_tx1_three_calls'] = await attempt(async () => (await new BatchCall(wallet, pC.calls.slice(0, 3)).send({ from: S.from, fee: S.fee })).receipt.status);
out.cases['C2_sponsored_tx2_two_calls'] = await attempt(async () => (await new BatchCall(wallet, pC.calls.slice(3)).send({ from: S.from, fee: S.fee })).receipt.status);
out.stateC = await attempt(() => state(pC, S.from));
report(out);
process.exit(0);
