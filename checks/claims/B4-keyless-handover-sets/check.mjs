// B4 on a local network: three holders, each with its own PXE (EmbeddedWallet). The Handover
// contract is registered in each wallet with no keys (no deployment transaction, no secret).
// a opens game 1 to itself, passes to b; b's own PXE must discover the note to pass to c; c to a.
// Controls: a passing again after handing over fails; a second open of game 1 fails.
import { Contract } from '@aztec-labs/aztec.js/contracts';
import { Fr } from '@aztec-labs/aztec.js/fields';
import { setup, extraWallet, load, attempt, report, CHECK_DIR } from './common.mjs';

const art = load(`${CHECK_DIR}/target/handover-Handover.json`);
const { node, wallet: wa, accounts: [a] } = await setup(1);
const { wallet: wb, accounts: [b] } = await extraWallet(node, [1]);
const { wallet: wc, accounts: [c] } = await extraWallet(node, [2]);
const salt = Fr.random();
const reg = w => Contract.deploy(w, art, [], undefined, { salt, universalDeploy: true }).register();
const [ha, hb, hc] = [await reg(wa), await reg(wb), await reg(wc)];
// each wallet must know the other holders as senders/recipients only by address
const send = async (h, from, m, ...args) => (await h.methods[m](...args).send({ from })).receipt.status;
const out = { contract: String(ha.address), cases: {} };
out.cases['a_open_game1'] = await attempt(() => send(ha, a, 'open', 1n, a));
out.cases['second_open_game1_control'] = await attempt(() => send(hb, b, 'open', 1n, b));
out.cases['a_pass_to_b'] = await attempt(() => send(ha, a, 'pass', 1n, b));
out.cases['a_pass_again_control'] = await attempt(() => send(ha, a, 'pass', 1n, c));
out.cases['b_pass_to_c_from_own_pxe'] = await attempt(() => send(hb, b, 'pass', 1n, c));
out.cases['c_pass_to_a_from_own_pxe'] = await attempt(() => send(hc, c, 'pass', 1n, a));
out.aHoldsAtEnd = (await ha.methods.holds(a, 1n).simulate({ from: a })).result;
report(out);
process.exit(0);
