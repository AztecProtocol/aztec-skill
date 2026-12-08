// B25: price one more app call (dispatch self-call) and test whether proving time steps at powers of two.
// The contract (contract/) has no initializer and is only registered in this PXE, never deployed:
// profile() runs private execution, the kernels and (with skipProofGeneration false) the Chonk proof.
// Part 1 (gates): per-step circuit names and gate counts for one_mode, two_modes, three_modes and dispatch.
// Part 2 (proving): wall time of the client proof (stats.timings.proving) for each function, REPS times,
// interleaved, on this server through the PXE's native bb (bb.js NativeUnixSocket backend, THREADS threads).
// Note: profileMode 'gates' with skipProofGeneration false fails at v6.0.0 ("Expected bytecode in CircuitInput
// serialization": the gates mode empties each step's bytecode before proving). Proving runs use 'execution-steps'
// (keeps bytecode, computes no gate counts, so the bb process does only the proof).
// Besides wall time, each proof records the CPU time (user + system) the bb child process spent on it, read from
// /proc: on a shared, loaded machine CPU time is far steadier than wall time.
// Env: REPS (default 3), THREADS (default 16, the bb.js default cap), FNS (comma list, optional).
import { Contract } from '@aztec-labs/aztec.js/contracts';
import { Fr, Fq } from '@aztec-labs/aztec.js/fields';
import { getContractInstanceFromInstantiationParams } from '@aztec-labs/stdlib/contract';
import { createAztecNodeClient, waitForNode } from '@aztec-labs/aztec.js/node';
import { EmbeddedWallet } from '@aztec-labs/wallets/embedded';
import { load, report, sponsored, CHECK_DIR } from './common.mjs';

const REPS = Number(process.env.REPS ?? 3);
const THREADS = Number(process.env.THREADS ?? 16);
// The PXE's proverOrOptions.threads is ignored in Node: the first poseidon2 hash in the process (foundation crypto)
// already calls Barretenberg.initSingleton() with default options (16 threads), and the prover reuses that
// singleton. Initialise it here first so THREADS takes effect.
import { Barretenberg } from '@aztec-foundation/bb.js';
await Barretenberg.initSingleton({ threads: THREADS });
const art = load(`${CHECK_DIR}/contract/target/b25_call_cost-B25CallCost.json`);
const node = createAztecNodeClient(process.env.AZTEC_NODE_URL ?? 'http://localhost:8080');
await waitForNode(node);
const wallet = await EmbeddedWallet.create(node, { ephemeral: true, pxe: { proverEnabled: true } });
const acct = (await wallet.createSchnorrInitializerlessAccount(Fr.random(), Fr.random(), Fq.random())).address;
const paymentMethod = await sponsored(wallet);
const instance = await getContractInstanceFromInstantiationParams(art, { salt: Fr.random() });
await wallet.registerContract(instance, art);
const c = await Contract.at(instance.address, art, wallet);
const call = (fn) => (fn.startsWith('sweep') || fn === 'one_mode') ? c.methods[fn](3n) : c.methods[fn](0, 3n);
const out = { threads: THREADS, reps: REPS, gates: {}, proving: {} };

// CPU ticks (user + system) of every bb process under this Node process, from /proc (Linux only).
import { readFileSync, readdirSync } from 'node:fs';
function childPids(pid) {
  const out = [];
  for (const t of readdirSync(`/proc/${pid}/task`)) {
    try { out.push(...readFileSync(`/proc/${pid}/task/${t}/children`, 'utf8').trim().split(/\s+/).filter(Boolean).map(Number)); } catch {}
  }
  return out;
}
function bbCpuMs() {
  let ticks = 0;
  const walk = pid => { for (const c of childPids(pid)) { try {
    const st = readFileSync(`/proc/${c}/stat`, 'utf8'); const f = st.slice(st.lastIndexOf(')') + 2).split(' ');
    if (st.includes('(bb)')) {
      ticks += Number(f[11]) + Number(f[12]);
      if (process.env.DEBUG_BB) { const env = readFileSync(`/proc/${c}/environ`, 'utf8').split('\0').find(e => e.startsWith('HARDWARE_CONCURRENCY')); console.error('bb child', c, env, Number(f[11]) + Number(f[12])); }
    }
    walk(c);
  } catch {} } };
  walk(process.pid);
  return ticks * 10; // USER_HZ is 100 on Linux
}
const steps = r => r.executionSteps.map(s => `${s.functionName.split(':').pop()}=${s.gateCount}`);
const isPart = p => !process.env.PART || process.env.PART === p;
if (isPart('gates')) {
  for (const [fn, sel] of [['one_mode'], ['two_modes', 0], ['three_modes', 0], ['dispatch', 0], ['dispatch', 1]]) {
    const i = sel === undefined ? c.methods[fn](3n) : c.methods[fn](sel, 3n);
    const r = await i.profile({ profileMode: 'gates', skipProofGeneration: true, from: acct, fee: { paymentMethod } });
    const total = r.executionSteps.reduce((a, s) => a + (s.gateCount ?? 0), 0);
    out.gates[`${fn}${sel === undefined ? '' : `(sel=${sel})`}`] = { totalGates: total, nSteps: r.executionSteps.length, steps: steps(r) };
  }
}
if (isPart('proving')) {
  const fns = (process.env.FNS ?? 'sweep_0,sweep_30k,sweep_32k,sweep_34k,sweep_50k,sweep_64k,sweep_67k,sweep_100k,sweep_129k,sweep_133k,sweep_200k,one_mode,two_modes,three_modes,dispatch').split(',');
  for (let rep = 0; rep < REPS; rep++) {
    for (const fn of fns) {
      const c0 = bbCpuMs();
      const t0 = performance.now();
      const r = await call(fn).profile({ profileMode: 'execution-steps', skipProofGeneration: false, from: acct, fee: { paymentMethod } });
      const wall = performance.now() - t0;
      const cpu = bbCpuMs() - c0;
      (out.proving[fn] ??= { steps: r.executionSteps.map(s => s.functionName.split(':').pop()), provingMs: [], bbCpuMs: [], wallMs: [] });
      out.proving[fn].provingMs.push(Math.round(r.stats.timings.proving));
      out.proving[fn].bbCpuMs.push(cpu);
      out.proving[fn].wallMs.push(Math.round(wall));
      console.error(`rep ${rep} ${fn} proving ${Math.round(r.stats.timings.proving)} ms wall, bb cpu ${cpu} ms`);
    }
  }
  const med = a => [...a].sort((x, y) => x - y)[Math.floor(a.length / 2)];
  for (const v of Object.values(out.proving)) { v.medianProvingMs = med(v.provingMs); v.medianBbCpuMs = med(v.bbCpuMs); }
}
// Peak resident memory (VmHWM) of each bb child, and of this Node process, over the whole run.
const hwm = pid => Number((readFileSync(`/proc/${pid}/status`, 'utf8').match(/VmHWM:\s+(\d+)/) ?? [])[1] ?? 0);
out.peakMemMiB = { node: Math.round(hwm(process.pid) / 1024), bb: childPids(process.pid).filter(c => { try { return readFileSync(`/proc/${c}/stat`, 'utf8').includes('(bb)'); } catch { return false; } }).map(c => Math.round(hwm(c) / 1024)) };
report(out);
process.exit(0);
