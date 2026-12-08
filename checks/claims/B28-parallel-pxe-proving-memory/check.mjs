// B28: two PXEs (two EmbeddedWallets) in one Node process prove at once, against one after the other.
// Each PXE holds its own fresh initializerless account and registers B25's contract (never deployed); each proof
// is a real client proof of B25's sweep_200k transaction (about 409k gates over 6 circuits) via
// profile({ profileMode: 'execution-steps', skipProofGeneration: false }), fee through the SponsoredFPC.
// Recorded: the bb processes under this Node process (to see whether the PXEs share one prover), wall time,
// bb CPU time, and peak resident memory of bb and of Node, both sampled every 20 ms per phase and as VmHWM.
// MODE=series|parallel (default both: warm-up, series, then parallel). ROUNDS (default 2). FN (default sweep_200k).
// bb threads are left at the PXE default (16 in Node). A failed phase is recorded with its error and the run goes on.
import { readFileSync, readdirSync } from 'node:fs';
import { Contract } from '@aztec-labs/aztec.js/contracts';
import { Fr, Fq } from '@aztec-labs/aztec.js/fields';
import { getContractInstanceFromInstantiationParams } from '@aztec-labs/stdlib/contract';
import { createAztecNodeClient, waitForNode } from '@aztec-labs/aztec.js/node';
import { EmbeddedWallet } from '@aztec-labs/wallets/embedded';
import { load, report, sponsored, CHECK_DIR } from './common.mjs';

const FN = process.env.FN ?? 'sweep_200k';
const ROUNDS = Number(process.env.ROUNDS ?? 2);
const MODES = (process.env.MODE ?? 'series,parallel').split(',');
const art = load(`${CHECK_DIR}/../B25-app-call-cost-pow2/contract/target/b25_call_cost-B25CallCost.json`);
const node = createAztecNodeClient(process.env.AZTEC_NODE_URL ?? 'http://localhost:8080');
await waitForNode(node);

const children = pid => readdirSync(`/proc/${pid}/task`).flatMap(t => { try { return readFileSync(`/proc/${pid}/task/${t}/children`, 'utf8').trim().split(/\s+/).filter(Boolean).map(Number); } catch { return []; } });
const bbProcs = () => children(process.pid).filter(c => { try { return readFileSync(`/proc/${c}/stat`, 'utf8').includes('(bb)'); } catch { return false; } });
const status = (pid, key) => Number((readFileSync(`/proc/${pid}/status`, 'utf8').match(new RegExp(`${key}:\\s+(\\d+)`)) ?? [])[1] ?? 0) / 1024;
const cpuMs = pid => { const st = readFileSync(`/proc/${pid}/stat`, 'utf8'); const f = st.slice(st.lastIndexOf(')') + 2).split(' '); return (Number(f[11]) + Number(f[12])) * 10; };
const describe = pid => ({ pid, args: readFileSync(`/proc/${pid}/cmdline`, 'utf8').split('\0').slice(1, 4).join(' '), env: readFileSync(`/proc/${pid}/environ`, 'utf8').split('\0').find(e => e.startsWith('HARDWARE_CONCURRENCY')) });

async function makePxe() {
  const wallet = await EmbeddedWallet.create(node, { ephemeral: true, pxe: { proverEnabled: true } });
  const from = (await wallet.createSchnorrInitializerlessAccount(Fr.random(), Fr.random(), Fq.random())).address;
  const paymentMethod = await sponsored(wallet);
  const instance = await getContractInstanceFromInstantiationParams(art, { salt: Fr.random() });
  await wallet.registerContract(instance, art);
  const c = await Contract.at(instance.address, art, wallet);
  return () => c.methods[FN](3n).profile({ profileMode: 'execution-steps', skipProofGeneration: false, from, fee: { paymentMethod } });
}
const pxes = [await makePxe(), await makePxe()];
const out = { fn: FN, bbProcessesAfterSetup: bbProcs().map(describe), phases: [] };

async function phase(name, fn) {
  const bbs = bbProcs();
  const cpu0 = Object.fromEntries(bbs.map(p => [p, cpuMs(p)]));
  let peakBb = 0, peakNode = 0;
  const timer = setInterval(() => {
    try { peakBb = Math.max(peakBb, bbProcs().reduce((a, p) => a + status(p, 'VmRSS'), 0)); peakNode = Math.max(peakNode, status(process.pid, 'VmRSS')); } catch {}
  }, 20);
  const t0 = performance.now();
  let results, error;
  try { results = await fn(); } catch (e) { error = String(e?.message ?? e).split('\n').slice(0, 4).join(' | '); results = []; }
  const wall = performance.now() - t0;
  clearInterval(timer);
  const proving = results.map(r => Math.round(r.stats.timings.proving));
  const cpu = bbProcs().reduce((a, p) => a + cpuMs(p) - (cpu0[p] ?? 0), 0);
  const rec = { name, ...(error ? { error } : {}), wallMs: Math.round(wall), perTxProvingMs: proving, bbCpuMs: cpu, peakBbRssMiB: Math.round(peakBb), peakNodeRssMiB: Math.round(peakNode), bbHwmMiB: bbProcs().map(p => Math.round(status(p, 'VmHWM'))), nBb: bbProcs().length };
  out.phases.push(rec);
  console.error(JSON.stringify(rec));
}
await phase('warm-up: one proof on PXE 1', async () => [await pxes[0]()]);
await phase('single proof on PXE 2', async () => [await pxes[1]()]);
for (let r = 0; r < ROUNDS; r++) {
  if (MODES.includes('series')) await phase(`round ${r}: series, PXE 1 then PXE 2`, async () => [await pxes[0](), await pxes[1]()]);
  if (MODES.includes('parallel')) await phase(`round ${r}: parallel, both PXEs at once`, () => Promise.all([pxes[0](), pxes[1]()]));
  if (MODES.includes('parallel')) await phase(`round ${r}: after the parallel phase, one proof on PXE 1`, async () => [await pxes[0]()]);
}
out.bbProcessesAtEnd = bbProcs().map(describe);
report(out);
process.exit(0);
