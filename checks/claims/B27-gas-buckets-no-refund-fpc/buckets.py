#!/usr/bin/env python3
"""Price gas-limit buckets for a no-refund FPC (which charges gas limit x max fee per gas, whatever is used).
Usage: python3 -I buckets.py gas-2026-11-30.json fee-snapshot-2026-11-30.json
gas file: check.mjs output (billed L2/DA gas per call). fee file: skills/aztec-v6/scripts/fee_estimate.py --json.
Max fee per L2 gas is the wallet default: worst predicted min fee (ManaUsageEstimate.Limit) x 1.5.
Each call's limit is its simulated gas x 1.1 (EmbeddedWallet padding), rounded up to the first bucket that holds it.
DA gas is priced at 0 on today's networks (feePerDaGas 0), so DA limits cost nothing and are left out of the charge."""

import json
import sys

BUCKETS = [650_000, 900_000, 1_500_000]  # L2 gas; chosen from the measured calls (see the result entry)
PAD = 1.1
gas = json.load(open(sys.argv[1]))["rows"]
snap = json.load(open(sys.argv[2]))["snapshot"]
max_fee = max(int(p["feePerL2Gas"]) for p in snap["predicted"]["limit"]) * 1.5
cur = int(snap["currentMinFees"]["feePerL2Gas"])
net_max = snap["txsLimits"]["l2Gas"]
usd = snap["prices"]["aztecUsd"]
aztec = lambda g, f: g * f / 1e18
print(f"snapshot {snap['utc']}: current min fee {cur} per mana, wallet max fee {max_fee:.0f} per mana, AZTEC ${usd}")
print(
    f"network maximum {net_max} mana: charge {aztec(net_max, max_fee):.2f} AZTEC (${aztec(net_max, max_fee) * usd:.3f})"
)
for b in BUCKETS:
    c = aztec(b, max_fee)
    print(f"bucket {b:>9} mana: charge {c:.2f} AZTEC (${c * usd:.3f}), network maximum / bucket = {net_max / b:.1f}")
print()
print(f"{'call':50s} {'gas':>9} {'paid':>6} {'exact':>6} {'bucket':>9} {'charge':>6} {'netmax/charge':>13}")
for name, r in gas.items():
    g = r["l2"]
    lim = g * PAD
    b = next((x for x in BUCKETS if x >= lim), net_max)
    paid = aztec(g, cur)
    exact = aztec(lim, max_fee)
    ch = aztec(b, max_fee)
    print(f"{name:50s} {g:>9} {paid:>6.2f} {exact:>6.2f} {b:>9} {ch:>6.2f} {aztec(net_max, max_fee) / ch:>13.1f}")
print(
    "paid = gas x current min fee (what a refunding payer or Fee Juice pays); exact = 1.1 x gas at the max fee (no-refund FPC, per-call limits); charge = bucket at the max fee. All in AZTEC."
)
