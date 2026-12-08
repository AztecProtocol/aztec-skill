// B11: an account whose fallback key comes from a separate offline ("cold") seed.
// Hot seed H gives the four privacy secrets and the message-signing key; cold seed C gives only
// fbsk_m. The offline step turns C into the fallback PUBLIC key; the wallet never sees C or fbsk_m.
// The instance (SchnorrInitializerlessAccount, no deployment) is built by hand with PublicKeys whose
// fbpk hash comes from C, and the account is registered with pxe.registerAccount(keys, partialAddress),
// where `keys` carries the fallback and message-signing keys as public points only.
// Then the account receives a private mint, sends a private transfer and pays through the SponsoredFPC.
// Controls that must fail: wallet.registerContract with the hot seed alone (address mismatch);
// wallet.registerContract with MasterSecretKeys missing the fallback secret.
import { Fr, Fq } from '@aztec-labs/aztec.js/fields';
import { TokenContract } from '@aztec-labs/noir-contracts.js/Token';
import { SchnorrInitializerlessAccountContract } from '@aztec-labs/accounts/schnorr';
import { getContractInstanceFromInstantiationParams, computePartialAddress } from '@aztec-labs/stdlib/contract';
import { CompleteAddress } from '@aztec-labs/stdlib/contract';
import { deriveKeys, deriveMasterFallbackSecretKey, derivePublicKeyFromSecretKey, hashPublicKey, PublicKeys } from '@aztec-labs/stdlib/keys';
import { ContractFunctionInteraction } from '@aztec-labs/aztec.js/contracts';
import { setup, attempt, report } from './common.mjs';
import { freshAccount } from './mine.mjs';

const { node, wallet } = await setup(0);
const out = { cases: {} };
const pxe = wallet.pxe;

// Offline device: cold seed C, only its fallback PUBLIC key leaves the device.
const coldFbpk = await (async () => { const C = Fr.random(); return derivePublicKeyFromSecretKey(deriveMasterFallbackSecretKey(C)); })();

// Online wallet: hot seed H for everything else.
const H = Fr.random();
const hot = await deriveKeys(H);
const publicKeys = new PublicKeys(
  await hashPublicKey(hot.masterNullifierHidingPublicKey), hot.publicKeys.ivpkM,
  await hashPublicKey(hot.masterOutgoingViewingPublicKey), await hashPublicKey(hot.masterTaggingPublicKey),
  await hashPublicKey(hot.masterMessageSigningPublicKey), await hashPublicKey(coldFbpk));
const signingKey = Fq.random();
const contract = new SchnorrInitializerlessAccountContract(signingKey);
const artifact = await contract.getContractArtifact();
const instance = await getContractInstanceFromInstantiationParams(artifact, { salt: Fr.random(), publicKeys, immutablesHash: await contract.getImmutablesHash() });
const addr = instance.address;
out.account = String(addr);
out.hotOnlyFbpkHashDiffers = !(await hashPublicKey(hot.masterFallbackPublicKey)).equals(publicKeys.fbpkMHash);

// Controls: the stock wallet paths
out.cases['c1_control_registerContract_with_hot_seed'] = await attempt(() => wallet.registerContract(instance, artifact, H));
out.cases['c2_control_registerContract_MasterSecretKeys_without_fbsk'] = await attempt(() => wallet.registerContract(instance, artifact, {
  masterNullifierHidingSecretKey: hot.masterNullifierHidingSecretKey, masterIncomingViewingSecretKey: hot.masterIncomingViewingSecretKey,
  masterOutgoingViewingSecretKey: hot.masterOutgoingViewingSecretKey, masterTaggingSecretKey: hot.masterTaggingSecretKey,
  masterMessageSigningSecretKey: hot.masterMessageSigningSecretKey /* masterFallbackSecretKey withheld */ }));

// The proposed path: register the instance, then the account with public-only fallback key
await pxe.registerContractClass(artifact);
await pxe.registerContract(instance);
const keys = {
  masterNullifierHidingSecretKey: hot.masterNullifierHidingSecretKey,
  masterIncomingViewingSecretKey: hot.masterIncomingViewingSecretKey,
  masterOutgoingViewingSecretKey: hot.masterOutgoingViewingSecretKey,
  masterTaggingSecretKey: hot.masterTaggingSecretKey,
  masterMessageSigningPublicKey: hot.masterMessageSigningPublicKey,
  masterFallbackPublicKey: coldFbpk,
};
out.cases['1_pxe_registerAccount'] = await attempt(async () => String((await pxe.registerAccount(keys, await computePartialAddress(instance))).address));
out.registeredAddressMatches = out.cases['1_pxe_registerAccount'].ok && out.cases['1_pxe_registerAccount'].value === String(addr);
out.secretKeysHeldByPxe = Object.keys(await pxe.getAccountSecretKeys(addr));

// Teach the EmbeddedWallet this account (as B18 does): sign with it, simulate it with the stub.
const completeAddress = await CompleteAddress.create(addr, publicKeys, await computePartialAddress(instance));
const account = await contract.getAccount(completeAddress);
const origGet = wallet.getAccountFromAddress.bind(wallet);
wallet.getAccountFromAddress = async a => (a.equals(addr) ? account : origGet(a));
const origRetrieve = wallet.walletDB.retrieveAccount.bind(wallet.walletDB);
wallet.walletDB.retrieveAccount = async a => (a.equals(addr) ? { type: 'schnorr_initializerless' } : origRetrieve(a));
// List it among the wallet's accounts so simulations swap in the stub class for it (EmbeddedWallet.buildAccountOverrides).
const origAccounts = wallet.getAccounts.bind(wallet);
wallet.getAccounts = async () => [...(await origAccounts()), { alias: 'cold-fallback', item: addr }];
// Store the signing public key in the PXE capsule (the initializerless account's utility "constructor").
const pk = await contract.getSigningPublicKey();
const ctor = artifact.functions.find(f => f.name === 'constructor');
out.cases['2_store_signing_key_capsule'] = await attempt(async () => { await new ContractFunctionInteraction(wallet, addr, ctor, [pk.x, pk.y]).simulate({ from: addr }); return 'ok'; });

// Use it: receive a private mint, transfer privately, paying through the SponsoredFPC
const minter = await freshAccount(wallet);
const other = await freshAccount(wallet);
const { contract: token } = await TokenContract.deploy(wallet, minter.from, 'Test', 'TST', 18).send({ from: minter.from, fee: minter.fee });
await token.methods.mint_to_private(addr, 100n).send({ from: minter.from, fee: minter.fee });
out.balanceAfterMint = await attempt(async () => (await token.methods.balance_of_private(addr).simulate({ from: addr })).result);
out.cases['3_private_transfer_from_cold_fallback_account'] = await attempt(async () => (await token.methods.transfer(other.from, 30n).send({ from: addr, fee: minter.fee })).receipt.status);
out.balanceAfterTransfer = await attempt(async () => (await token.methods.balance_of_private(addr).simulate({ from: addr })).result);
out.recipientBalance = await attempt(async () => (await token.methods.balance_of_private(other.from).simulate({ from: other.from })).result);
report(out);
process.exit(0);
