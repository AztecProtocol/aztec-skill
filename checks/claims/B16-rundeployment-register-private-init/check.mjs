// B16: runDeployment's two contract modes for a private-only contract (PrivateOnly).
//   pc   : mode 'register' (no tx), then an action calls its private initializer, then an action calls ping().
//   pc2  : mode 'register', never initialised (control: ping must fail).
//   pub  : mode 'publish' (control: the instance must be published).
// After the run: is pc's instance published (node.getContract)? Did its initializer and ping land?
import { mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { Contract } from '@aztec-labs/aztec.js/contracts';
import { Fr } from '@aztec-labs/aztec.js/fields';
import { runDeployment } from '@aztec-labs/aztec/deploy';
import { createAztecNodeClient } from '@aztec-labs/aztec.js/node';
import { AztecAddress } from '@aztec-labs/stdlib/aztec-address';
import { load, attempt, report, sponsored, CHECK_DIR } from './common.mjs';

const artifact = load(`${CHECK_DIR}/contract/target/private_only-PrivateOnly.json`);
const PrivateOnly = { artifact, at: (a, w) => Contract.at(a, artifact, w) };
const nodeUrl = process.env.AZTEC_NODE_URL ?? 'http://localhost:8080';
const node = createAztecNodeClient(nodeUrl);
const out = { cases: {}, events: [] };
const salt = Fr.random();
const admin = r => r.account('admin');
let initRan = false, pingRan = false;

out.cases['runDeployment'] = await attempt(() => runDeployment({
  node: nodeUrl,
  local: true,
  salt,
  stateDir: mkdtempSync(join(tmpdir(), 'b16-')),
  accounts: { admin: { secret: Fr.random() } },
  reporter: { onPlan: p => { out.plan = JSON.parse(JSON.stringify(p, (k, v) => (typeof v === 'bigint' ? v.toString() : v))); }, onUnitSettled: (u, r) => out.events.push({ label: u.label, kind: u.kind, txHash: r.txHash ? String(r.txHash) : undefined }), onUnitError: (u, e) => out.events.push({ label: u.label, error: String(e?.message ?? e) }), onComplete: s => { out.summary = JSON.parse(JSON.stringify(s, (k, v) => (typeof v === 'bigint' ? v.toString() : v))); } },
  steps: {
    pc: { kind: 'contract', contract: PrivateOnly, mode: 'register', deployer: admin, initializerArgs: r => [r.account('admin')] },
    pc2: { kind: 'contract', contract: PrivateOnly, mode: 'register', deployer: admin, salt: Fr.random(), initializerArgs: r => [r.account('admin')] },
    pub: { kind: 'contract', contract: PrivateOnly, mode: 'publish', deployer: admin, salt: Fr.random(), initializerArgs: r => [r.account('admin')] },
    init: { kind: 'action', from: admin, dependsOn: ['pc'], done: async () => initRan,
      call: ctx => { initRan = true; return ctx.instance('pc').methods.constructor(ctx.account('admin')); } },
    use: { kind: 'action', from: admin, dependsOn: ['pc', 'init'], done: async () => pingRan,
      call: ctx => { pingRan = true; return ctx.instance('pc').methods.ping(); } },
  },
  output: async ctx => {
    const a = ctx.account('admin');
    out.addresses = { admin: String(a), pc: String(ctx.contract('pc')), pc2: String(ctx.contract('pc2')), pub: String(ctx.contract('pub')) };
    const pm = await sponsored(ctx.wallet);
    out.cases['pc_ping_again_after_run'] = await attempt(async () => (await ctx.instance('pc').methods.ping().send({ from: a, fee: { paymentMethod: pm } })).receipt.status);
    out.cases['control_pc2_ping_uninitialised'] = await attempt(async () => (await ctx.instance('pc2').methods.ping().send({ from: a, fee: { paymentMethod: pm } })).receipt.status);
    out.cases['control_pc_initialise_twice'] = await attempt(async () => (await ctx.instance('pc').methods.constructor(a).send({ from: a, fee: { paymentMethod: pm } })).receipt.status);
  },
}));
const pub = async k => out.addresses ? !!(await node.getContract(AztecAddress.fromStringUnsafe(out.addresses[k]))) : 'n/a';
const fx = async h => { const e = (await node.getTxEffect((await import('@aztec-labs/stdlib/tx')).TxHash.fromString(h))).data; return { nullifiers: e.nullifiers.length, contractClassLogs: e.contractClassLogs?.length, privateLogs: e.privateLogs.length }; };
for (const ev of out.events) if (ev.txHash) ev.effects = await fx(ev.txHash);
out.published = { pc: await pub('pc'), pc2: await pub('pc2'), pub: await pub('pub') };
report(out);
process.exit(0);
