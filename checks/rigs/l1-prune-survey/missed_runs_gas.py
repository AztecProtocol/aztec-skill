# Missed Aztec slots on one rollup: how long the runs of empty slots are, and how the miss rate varies with L1 base fee.
# Written for §18.11 of the skill (2026-11-23): checks whether missed checkpoints come in pairs (proposer pipelining: a
# checkpoint that never lands also sinks the next slot's checkpoint, which was built on it) and whether misses cluster
# when L1 gas is high.
#
# Usage: python3 -I missed_runs_gas.py <this dir> <net> <rollup> <fromBlock> <toBlock or 'head'> <cache dir>
# Data: CheckpointProposed logs (eth_getLogs) and per-block base fees (eth_feeHistory, 1024 blocks per call), both
# cached as JSON in <cache dir> so a rerun does not refetch. Genesis time comes from getGenesisTime() (selector
# 0x723d8e96). A slot is (timestamp - genesis) // 72.
#
# Method notes for a reader:
# - A slot "has a checkpoint" if a CheckpointProposed log has an L1 timestamp inside it. The rollup only accepts a
#   checkpoint in its own slot (ProposeLib.validateHeader), so the L1 timestamp's slot is the checkpoint's slot.
# - The base fee for a slot is the median base fee of the L1 blocks whose timestamps fall in that slot. L1 block
#   timestamps are derived as 12 s per block from a reference block, which holds post-merge except for missed L1
#   slots (they shift later blocks by 12 s each, so the derived timestamp drifts early; acceptable for bucketing).
#   To avoid that drift, the script reads the reference timestamp at the start of every 1024-block feeHistory window.
import datetime
import json
import os
import statistics as st
import sys

sys.path.insert(0, sys.argv[1])
from rpc import call, logs

net, addr, frm, to_arg, cache = sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5], sys.argv[6]
os.makedirs(cache, exist_ok=True)
SLOT = 72
TOPIC = "0x6ff492bf2b4ca1b93a175167d14b3e46085b935cab3f39ca94013000799b93a0"  # CheckpointProposed
head = int(call(net, "eth_blockNumber", []), 16)
to = head if to_arg == "head" else int(to_arg)
genesis = int(call(net, "eth_call", [{"to": addr, "data": "0x723d8e96"}, "latest"]), 16)

lf = os.path.join(cache, f"props_{addr[2:8]}_{frm}_{to}.json")
if os.path.exists(lf):
    props = json.load(open(lf))
else:
    ls = logs(net, addr, frm, to, [[TOPIC]], chunk=50000)
    props = [{"bn": int(l["blockNumber"], 16), "ts": int(l.get("blockTimestamp", "0x0"), 16)} for l in ls]
    json.dump(props, open(lf, "w"))

ff = os.path.join(cache, f"fees_{frm}_{to}.json")
if os.path.exists(ff):
    fees = {int(k): v for k, v in json.load(open(ff)).items()}  # block number -> [timestamp, baseFee wei]
else:
    fees = {}
    a = frm
    while a <= to:
        n = min(1024, to - a + 1)
        last = a + n - 1
        r = call(net, "eth_feeHistory", [hex(n), hex(last), []])
        oldest = int(r["oldestBlock"], 16)
        t0 = int(call(net, "eth_getBlockByNumber", [hex(oldest), False])["timestamp"], 16)
        for i, bf in enumerate(r["baseFeePerGas"][:n]):
            fees[oldest + i] = [t0 + 12 * i, int(bf, 16)]
        a = last + 1
        print("fees", a, file=sys.stderr, flush=True)
    json.dump(fees, open(ff, "w"))

slot = lambda ts: (ts - genesis) // SLOT
have = {slot(p["ts"]) for p in props}
s0, s1 = min(have), max(have)
print(f"== {net} {addr}, genesis {genesis}, L1 {frm}..{to}, slots {s0}..{s1} ({s1 - s0 + 1} slots)")
missed = [s for s in range(s0, s1 + 1) if s not in have]
print(f"slots with a checkpoint {len(have)}, empty {len(missed)} ({100 * len(missed) / (s1 - s0 + 1):.2f}%)")

# Run lengths of consecutive empty slots.
runs = []
run = 0
for s in range(s0, s1 + 2):
    if s <= s1 and s not in have:
        run += 1
    elif run:
        runs.append(run)
        run = 0
hist = {}
for r in runs:
    hist[r] = hist.get(r, 0) + 1
print("runs of empty slots, length: count (slots in such runs):")
for k in sorted(hist):
    print(f"  {k}: {hist[k]} ({k * hist[k]})")
print(
    f"runs: {len(runs)}; single-slot runs {hist.get(1, 0)}; two-slot runs {hist.get(2, 0)}; longer {sum(v for k, v in hist.items() if k > 2)}"
)

# Miss rate by L1 base fee (median base fee of the L1 blocks inside the slot).
by_slot = {}
for bn, (ts, bf) in fees.items():
    by_slot.setdefault(slot(ts), []).append(bf)
edges = [0, 0.5, 1, 2, 3, 5, 10, 20, 1e9]  # gwei
buckets = {i: [0, 0] for i in range(len(edges) - 1)}  # [slots, empty]
for s in range(s0, s1 + 1):
    if s not in by_slot:
        continue
    g = st.median(by_slot[s]) / 1e9
    for i in range(len(edges) - 1):
        if edges[i] <= g < edges[i + 1]:
            buckets[i][0] += 1
            buckets[i][1] += s not in have
            break
print("empty-slot rate by the slot's median L1 base fee:")
for i, (n, m) in buckets.items():
    if n:
        print(f"  {edges[i]:g} to {edges[i + 1]:g} gwei: {n} slots, {m} empty ({100 * m / n:.1f}%)")
allg = [st.median(v) / 1e9 for s, v in by_slot.items() if s0 <= s <= s1]
print(
    f"base fee over the period: median {st.median(allg):.2f} gwei, p90 {sorted(allg)[int(0.9 * len(allg))]:.2f}, max {max(allg):.2f}"
)
d = lambda s: datetime.datetime.fromtimestamp(genesis + s * SLOT, datetime.UTC).strftime("%Y-%m-%d %H:%M")
print(f"first slot {d(s0)} UTC, last slot {d(s1)} UTC")
