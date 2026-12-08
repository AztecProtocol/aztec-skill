// B26: groth16-verifier v0.1.0 inside Aztec private functions, run on the local network (proving off unless PROVE=1).
// verify_fixed: the saved Circom multiplier proof under the compiled-in test key; control: the proof with A negated.
// verify_runtime: the same proof with the key passed at runtime; returns the key hash.
// vectors.json comes from vector_to_json.py (v0.1.0 test vectors). The contract is registered only, never deployed.
// PROVE=1 also profiles each call with a real client proof (PXE native bb, 16 threads, this server).
import { readFileSync } from 'node:fs';
import { Contract } from '@aztec-labs/aztec.js/contracts';
import { Fr, Fq } from '@aztec-labs/aztec.js/fields';
import { getContractInstanceFromInstantiationParams } from '@aztec-labs/stdlib/contract';
import { createAztecNodeClient, waitForNode } from '@aztec-labs/aztec.js/node';
import { EmbeddedWallet } from '@aztec-labs/wallets/embedded';
import { load, report, attempt, sponsored, CHECK_DIR } from './common.mjs';

const conv = v => Array.isArray(v) ? v.map(conv) : (v === 'true' ? true : v === 'false' ? false : BigInt(v));
const V = JSON.parse(readFileSync(`${CHECK_DIR}/vectors.json`, 'utf8'));
const F = Object.fromEntries(Object.entries(V.fixed).map(([k, v]) => [k, conv(v)]));
const R = Object.fromEntries(Object.entries(V.runtime).map(([k, v]) => [k, Array.isArray(v) ? conv(v) : Object.fromEntries(Object.entries(v).map(([a, b]) => [a, conv(b)]))]));
const art = load(`${CHECK_DIR}/contract/target/b26_groth16-B26Groth16.json`);
const node = createAztecNodeClient(process.env.AZTEC_NODE_URL ?? 'http://localhost:8080');
await waitForNode(node);
const PROVE = process.env.PROVE === '1';
const wallet = await EmbeddedWallet.create(node, { ephemeral: true, pxe: { proverEnabled: PROVE } });
const from = (await wallet.createSchnorrInitializerlessAccount(Fr.random(), Fr.random(), Fq.random())).address;
const paymentMethod = await sponsored(wallet);
const instance = await getContractInstanceFromInstantiationParams(art, { salt: Fr.random() });
await wallet.registerContract(instance, art);
const c = await Contract.at(instance.address, art, wallet);

const fixed = raw => c.methods.verify_fixed(F.INPUTS, raw, F.RESIDUE, F.GLV_COMPONENTS, F.ACCUMULATORS, F.QUOTIENT, F.BLOCK_RESIDUALS);
const K = R.KEY;
const runtime = proof => c.methods.verify_runtime(K.alpha, K.beta, K.gamma, K.delta, K.ic, R.INPUTS, proof, R.CLAIMED_L, R.MAGNITUDES, R.NEGATIVE, R.RESIDUE, R.ACCUMULATORS, R.QUOTIENT, R.BLOCK_RESIDUALS);
const opts = { from, fee: { paymentMethod } };
const out = { cases: {} };
out.cases.fixed_valid = await attempt(async () => (await fixed(F.RAW).simulate(opts)).result);
out.cases.fixed_negated_a_control = await attempt(async () => (await fixed(F.RAW_NEGATED_A).simulate(opts)).result);
out.cases.runtime_valid_returns_key_hash = await attempt(async () => String((await runtime(R.PROOF).simulate(opts)).result));
out.cases.runtime_negated_a_control = await attempt(async () => String((await runtime(R.PROOF_NEGATED_A).simulate(opts)).result));
const prof = async (i, mode, skip) => {
  const t0 = performance.now();
  const r = await i.profile({ ...opts, profileMode: mode, skipProofGeneration: skip });
  return { steps: r.executionSteps.map(s => `${s.functionName.split(':').pop()}${s.gateCount ? '=' + s.gateCount : ''}`), provingMs: r.stats.timings.proving && Math.round(r.stats.timings.proving), wallMs: Math.round(performance.now() - t0) };
};
out.cases.fixed_tx_gates = await attempt(() => prof(fixed(F.RAW), 'gates', true));
out.cases.runtime_tx_gates = await attempt(() => prof(runtime(R.PROOF), 'gates', true));
if (PROVE) {
  for (let i = 0; i < 2; i++) {
    out.cases[`fixed_prove_${i}`] = await attempt(() => prof(fixed(F.RAW), 'execution-steps', false));
    out.cases[`runtime_prove_${i}`] = await attempt(() => prof(runtime(R.PROOF), 'execution-steps', false));
  }
}
report(out);
process.exit(0);
