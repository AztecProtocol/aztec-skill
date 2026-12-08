// Helpers for this check: a fresh initializerless account that pays through the local SponsoredFPC,
// and a block producer that pays the same way (avoids the shared prefunded accounts).
import { Fr, Fq } from '@aztec-labs/aztec.js/fields';
import { ExecutionPayload, mergeExecutionPayloads } from '@aztec-labs/stdlib/tx';
import { sponsored } from './common.mjs';

export async function freshAccount(wallet) {
  const pm = await sponsored(wallet);
  const acct = await wallet.createSchnorrInitializerlessAccount(Fr.random(), Fr.random(), Fq.random());
  const from = acct.address;
  const fee = { paymentMethod: pm };
  const block = async () => (await wallet.sendTx(mergeExecutionPayloads([await pm.getExecutionPayload(), ExecutionPayload.empty()]), { from })).receipt?.status;
  return { from, fee, pm, block };
}
