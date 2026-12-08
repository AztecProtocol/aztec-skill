// measure-account-types.mjs: does the Schnorr account flavour change the mana of a public call?
//
// For an AI reader: measure-gas.mjs sends from the local network's initializerless Schnorr test
// accounts. A builder's operator is often a classic Schnorr account (signing key in a note, deployed
// with an initializer). This script sends the same Token.transfer_in_public from both flavours, paid
// the same way (the SponsoredFPC, local networks only), so the only difference is the account.
// It also measures the initializerless account paying from its own Fee Juice, to show the cost of
// the fee-payment path itself. Run with run-measure.sh's method: MEASURE_SCRIPT=measure-account-types.mjs.
import { createAztecNodeClient, waitForNode } from '@aztec-labs/aztec.js/node';
import { EmbeddedWallet } from '@aztec-labs/wallets/embedded';
import { getInitialTestAccountsData } from '@aztec-labs/accounts/testing';
import { TokenContract } from '@aztec-labs/noir-contracts.js/Token';
import { SponsoredFPCContract } from '@aztec-labs/noir-contracts.js/SponsoredFPC';
import { SponsoredFeePaymentMethod } from '@aztec-labs/aztec.js/fee/testing';
import { getContractInstanceFromInstantiationParams } from '@aztec-labs/stdlib/contract';
import { Fr, Fq } from '@aztec-labs/aztec.js/fields';

const node = createAztecNodeClient(process.env.AZTEC_NODE_URL ?? 'http://localhost:8080');
await waitForNode(node);
const wallet = await EmbeddedWallet.create(node, { ephemeral: true });
const [a0] = await getInitialTestAccountsData();
const alice = (await wallet.createSchnorrInitializerlessAccount(a0.secret, a0.salt, a0.signingKey)).address;

const fpc = await getContractInstanceFromInstantiationParams(SponsoredFPCContract.artifact, { salt: new Fr(0) });
await wallet.registerContract(fpc, SponsoredFPCContract.artifact);
const sponsored = new SponsoredFeePaymentMethod(fpc.address);

// a classic Schnorr account, deployed (initializer run) through the SponsoredFPC
const classicMgr = await wallet.createSchnorrAccount(Fr.random(), Fr.random(), Fq.random());
const classic = classicMgr.address;
const dm = await classicMgr.getDeployMethod();
await dm.send({ from: alice, fee: { paymentMethod: sponsored } });

const { contract: token } = await TokenContract.deploy(wallet, alice, 'Test', 'TST', 18).send({ from: alice });
await token.methods.mint_to_public(alice, 1000n).send({ from: alice });
await token.methods.mint_to_public(classic, 1000n).send({ from: alice });

const out = [];
async function m(label, from, fee) {
  const i = token.methods.transfer_in_public(from, alice, 1n, 0n);
  const sim = await i.simulate({ from, includeMetadata: true, fee });
  const { receipt } = await i.send({ from, fee });
  const fees = (await node.getBlock(receipt.blockNumber)).header.globalVariables.gasFees;
  const row = { label, billed: sim.gasUsed.billedGas, impliedMana: (receipt.transactionFee / fees.feePerL2Gas).toString() };
  out.push(row);
  console.error(label, JSON.stringify(row.billed), row.impliedMana);
}
await m('initializerless Schnorr, own Fee Juice', alice, undefined);
await m('initializerless Schnorr, SponsoredFPC', alice, { paymentMethod: sponsored });
await m('classic Schnorr, SponsoredFPC', classic, { paymentMethod: sponsored });
console.log(JSON.stringify(out, (k, v) => (typeof v === 'bigint' ? v.toString() : v), 2));
process.exit(0);
