# Summarise one rollup's events: prunes, invalidations, missed slots, proof latency.
import datetime
import json
import statistics as st
import sys

SLOT, EPOCH = 72, 32


def d(ts):
    return datetime.datetime.fromtimestamp(ts, datetime.UTC).strftime("%Y-%m-%d %H:%M")


def pct(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(p * len(xs)))] if xs else None


f, genesis = sys.argv[1], int(sys.argv[2])
D = json.load(open(f))
rows = sorted(D["rows"], key=lambda r: (r["bn"], r["li"]))
slot = lambda ts: (ts - genesis) // SLOT
props = [r for r in rows if r["ev"] in ("CheckpointProposed", "CheckpointProposedV3", "L2BlockProposed")]
if not props:
    print(f, "no proposals")
    sys.exit()
first, last = props[0], props[-1]
s0, s1 = slot(first["ts"]), slot(last["ts"])
slots_with = len({slot(r["ts"]) for r in props})
span = s1 - s0 + 1
print(f"== {D['net']} {D['addr']}")
print(f"period: L1 {first['bn']}..{last['bn']} ({d(first['ts'])} .. {d(last['ts'])} UTC), fetched to head {D['head']}")
print(
    f"proposals {len(props)}, slots spanned {span}, slots with a checkpoint {slots_with}, missed {span - slots_with} ({100 * (span - slots_with) / span:.2f}%)"
)
# longest gaps
ss = sorted({slot(r["ts"]) for r in props})
gaps = sorted(((b - a - 1, a, b) for a, b in zip(ss, ss[1:])), reverse=True)[:5]
print("longest runs of empty slots:", [(g, d(genesis + (a + 1) * SLOT)) for g, a, b in gaps])
# replay tips
tip = props[0]["n"] - 1
proven = 0
anomalies = 0
prunes = []
invs = []
proofs = {}
cp_ts = {}
for r in rows:
    e = r["ev"]
    if e in ("CheckpointProposed", "CheckpointProposedV3", "L2BlockProposed"):
        if r["n"] != tip + 1:
            anomalies += 1
        tip = r["n"]
        cp_ts[r["n"]] = r["ts"]
    elif e == "PrunedPending":
        prunes.append((r, r["pending"] - r["proven"], tip, proven))
        tip = r["proven"]
    elif e in ("CheckpointInvalidated", "BlockInvalidated"):
        invs.append((r, tip - r["n"] + 1, proven))
        tip = r["n"] - 1
    elif e == "L2ProofVerified":
        if r["n"] not in proofs:
            proofs[r["n"]] = r
        proven = max(proven, r["n"])
print(f"sequence anomalies (proposal not tip+1): {anomalies}")
print(f"prunes: {len(prunes)}")
for r, k, t, p in prunes:
    print(
        f"  {d(r['ts'])} L1 {r['bn']} proven={r['proven']} pending={r['pending']} removed {k} checkpoints (replayed tip {t}, replayed proven {p}) tx {r['tx']}"
    )
print(f"invalidations: {len(invs)}")
for r, k, p in invs:
    print(f"  {d(r['ts'])} L1 {r['bn']} checkpoint {r['n']} removed {k} checkpoints (proven tip then {p}) tx {r['tx']}")
nprov = sum(1 for r in rows if r["ev"] == "L2ProofVerified")
# proof latency: first proof per end checkpoint, vs epoch end of that checkpoint
lat_end, lat_cp = [], []
for n, r in proofs.items():
    if n in cp_ts:
        ep = slot(cp_ts[n]) // EPOCH
        epoch_end = genesis + (ep + 1) * EPOCH * SLOT
        lat_end.append(r["ts"] - epoch_end)
        lat_cp.append(r["ts"] - cp_ts[n])
print(f"proof submissions {nprov}, distinct proven-to checkpoints {len(proofs)}")
if lat_end:
    m = lambda xs: (
        f"median {st.median(xs) / 60:.1f} min, p90 {pct(xs, 0.9) / 60:.1f}, max {max(xs) / 60:.1f}, min {min(xs) / 60:.1f}"
    )
    print("first proof after its epoch's end:", m(lat_end))
    print("first proof after its last checkpoint landed:", m(lat_cp))
    ex = sorted(proofs.values(), key=lambda r: r["bn"])[len(proofs) // 2]
    print("example proof tx", ex["tx"], d(ex["ts"]), "to checkpoint", ex["n"])
ex = props[len(props) // 2]
print("example proposal tx", ex["tx"], d(ex["ts"]), "checkpoint", ex["n"])
# per-epoch: when did the proven tip first cover the epoch's last checkpoint (replayed, honouring prunes)?
ep_last = {}
tip = props[0]["n"] - 1
live = {}  # checkpoint n -> ts on current chain
proven = 0
ep_done = []
for r in rows:
    e = r["ev"]
    if e in ("CheckpointProposed", "CheckpointProposedV3", "L2BlockProposed"):
        live[r["n"]] = r["ts"]
        tip = r["n"]
    elif e == "PrunedPending":
        for n in [n for n in live if n > r["proven"]]:
            del live[n]
        tip = r["proven"]
    elif e in ("CheckpointInvalidated", "BlockInvalidated"):
        for n in [n for n in live if n >= r["n"]]:
            del live[n]
        tip = r["n"] - 1
    elif e == "L2ProofVerified" and r["n"] > proven:
        newly = [n for n in live if proven < n <= r["n"]]
        proven = r["n"]
        eps = {}
        for n in newly:
            eps.setdefault(slot(live[n]) // EPOCH, []).append(n)
        for ep, ns in eps.items():
            # epoch counted proven only if no later live checkpoint in same epoch remains unproven
            if not any(n > proven and slot(t) // EPOCH == ep for n, t in live.items()):
                ep_done.append(
                    (ep, r["ts"] - (genesis + (ep + 1) * EPOCH * SLOT), r["ts"] - (genesis + ep * EPOCH * SLOT))
                )
seen = {}
for ep, a, b in ep_done:
    seen.setdefault(ep, (a, b))
A = [a for a, b in seen.values()]
B = [b for a, b in seen.values()]
if A:
    print(
        f"epochs fully proven {len(seen)}; epoch end -> proven: median {st.median(A) / 60:.1f} min, p90 {pct(A, 0.9) / 60:.1f}, max {max(A) / 60:.1f}; epoch start -> proven: median {st.median(B) / 60:.1f} min, max {max(B) / 60:.1f}"
    )
# context for each prune: epochs of the removed checkpoints, deadline, and the empty-slot run before it
cp_hist = {}
for r in rows:
    if r["ev"] in ("CheckpointProposed", "CheckpointProposedV3", "L2BlockProposed"):
        cp_hist.setdefault(r["n"], []).append(r)
for r, k, t, p in prunes:
    rem = [
        max(
            (x for x in cp_hist.get(n, []) if (x["bn"], x["li"]) < (r["bn"], r["li"])), key=lambda x: (x["bn"], x["li"])
        )
        for n in range(r["proven"] + 1, r["pending"] + 1)
    ]
    eps = sorted({slot(x["ts"]) // EPOCH for x in rem})
    deadline = genesis + (eps[0] + 2) * EPOCH * SLOT
    lastprop = max((x["ts"] for x in props if x["bn"] < r["bn"]), default=0)
    lastproof = max((x["ts"] for x in rows if x["ev"] == "L2ProofVerified" and x["bn"] < r["bn"]), default=0)
    print(
        f"  prune {d(r['ts'])}: removed checkpoints span epochs {eps} ({d(rem[0]['ts'])} .. {d(rem[-1]['ts'])}); deadline {d(deadline)}; last proposal before {d(lastprop)}; last proof before {d(lastproof)}"
    )
