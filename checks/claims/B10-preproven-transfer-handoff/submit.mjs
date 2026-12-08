// B10 helper, run as a separate process: read a serialised Tx (hex file), send it to the node, wait.
// Prints one JSON line: { ok, txHash, status } or { ok: false, error }.
import { readFileSync } from 'node:fs';
import { createAztecNodeClient, waitForTx } from '@aztec-labs/aztec.js/node';
import { Tx } from '@aztec-labs/stdlib/tx';
const node = createAztecNodeClient(process.env.AZTEC_NODE_URL ?? 'http://localhost:8080');
const tx = Tx.fromBuffer(Buffer.from(readFileSync(process.argv[2], 'utf8'), 'hex'));
const txHash = tx.getTxHash();
try {
  await node.sendTx(tx);
  const r = await waitForTx(node, txHash, { timeout: 120 });
  console.log(JSON.stringify({ ok: true, txHash: String(txHash), status: r.status }));
} catch (e) {
  console.log(JSON.stringify({ ok: false, txHash: String(txHash), error: String(e?.message ?? e).split('\n')[0] }));
}
process.exit(0);
