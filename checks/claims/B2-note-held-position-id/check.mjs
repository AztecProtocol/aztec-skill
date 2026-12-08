// B2 on a local network: does a fresh PXE holding only the account's keys rediscover the
// note-held position id and keep using the position?
// Wallet 1 (account 0) deploys Positions and opens a note-held position. Wallet 2 is a new,
// empty EmbeddedWallet given only account 0's secret, salt and signing key (plus the contract's
// address and artifact). It reads the position keys through note sync, reads the public balance,
// and adds to the position. Control: wallet 3 holding only account 1 sees no position and
// cannot add.
import { Contract } from '@aztec-labs/aztec.js/contracts';
import { setup, extraWallet, load, attempt, report, CHECK_DIR } from './common.mjs';

const art = load(`${CHECK_DIR}/target/positions-Positions.json`);
const { node, wallet: w1, accounts: [a] } = await setup(1);
const deployed = await Contract.deploy(w1, art, []).send({ from: a, skipInitialization: true });
const p1 = deployed.contract;
const instance = await w1.getContractMetadata(p1.address).then(m => m.instance ?? m.contractInstance);
const out = { contract: String(p1.address), cases: {} };
out.cases['w1_open_position_5'] = await attempt(async () => (await p1.methods.open_position(5n).send({ from: a })).receipt.status);
const keys1 = (await p1.methods.random_keys(a).simulate({ from: a })).result;
out.w1Keys = keys1.storage?.slice(0, Number(keys1.len)).map(String) ?? keys1;

// A fresh PXE with only account 0's keys.
const { wallet: w2, accounts: [a2] } = await extraWallet(node, [0]);
await w2.registerContract(instance, art);
const p2 = await Contract.at(p1.address, art, w2);
const keys2 = (await p2.methods.random_keys(a2).simulate({ from: a2 })).result;
out.w2Keys = keys2.storage?.slice(0, Number(keys2.len)).map(String) ?? keys2;
out.w2SeesSameKey = JSON.stringify(out.w1Keys) === JSON.stringify(out.w2Keys) && out.w2Keys.length === 1;
out.cases['w2_add_7'] = await attempt(async () => (await p2.methods.add_to_position(7n).send({ from: a2 })).receipt.status);
out.balanceAfter = (await p1.methods.position(out.w1Keys[0]).simulate({ from: a })).result;

// Control: a third PXE with a different account.
const { wallet: w3, accounts: [b] } = await extraWallet(node, [1]);
await w3.registerContract(instance, art);
const p3 = await Contract.at(p1.address, art, w3);
const keys3 = (await p3.methods.random_keys(b).simulate({ from: b })).result;
out.w3OtherAccountKeyCount = Number(keys3.len ?? keys3.length);
out.cases['w3_other_account_add_control'] = await attempt(async () => (await p3.methods.add_to_position(1n).send({ from: b })).receipt.status);
report(out);
process.exit(0);
