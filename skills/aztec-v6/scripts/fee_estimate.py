#!/usr/bin/env python3
"""fee_estimate.py: Aztec v6 transaction fees in mana, Fee Juice and US dollars, from live public data.

For an AI reader (read this first)
==================================
Durable method, no API keys, no accounts, Python 3 standard library only:

  1. Gas (mana = L2 gas, plus DA gas) comes from a measurement of the exact transaction shape
     on a local network, or from `simulate({ includeMetadata: true })` and
     `gasUsed.billedGas`. Gas does not depend on the network or the day. Built-in defaults
     below are the 2026-11-23 local-network measurements (aztec 6.0.0), made with
     checks/rigs/fee-estimate-rig in the skill's repository (output/measured-gas-2026-11-23.json).
  2. The fee per mana comes from the live mainnet node (`node_getCurrentMinFees`,
     `node_getPredictedMinFees`), cross-checked against the L1 rollup contract
     (`getManaMinFeeAt(now, true)`). It is in Fee Juice base units (1e-18 AZTEC) per mana.
  3. USD = Fee Juice x AZTEC/USD (CoinGecko by contract address, falling back to DefiLlama and
     Coinbase). Because the rollup prices mana in ETH and converts with its own ETH-per-AZTEC
     oracle, the USD fee mostly follows ETH costs x ETH/USD, not the AZTEC price; the script prints
     both routes so a drift between oracle and market shows up.
  4. Bounds: the script re-runs the rollup's fee formula (a port of FeeLib.getManaMinFeeComponentsAt)
     with other L1 gas prices, congestion and protocol-fee-margin values, holding the rest at today's
     on-chain values.

What the fee formula is (v6 FeeLib.sol, all per mana, in wei of ETH before conversion):
  sequencer = (520,000 x L1 base fee + 3 blobs x 131,072 x L1 blob base fee) / manaTarget
  prover    = 2,500,000 x L1 base fee / epochDuration / manaTarget + provingCostPerMana (governance)
  min fee   = (sequencer + prover) x congestionMultiplier, where the multiplier is
              (1 + margin) x e^(excessMana / (manaTarget x 8.547)), and 1.0 when uncongested at margin 0
  in Fee Juice = min fee x 1e12 / ethPerFeeAsset (the rollup's oracle, moves at most 1% per checkpoint)
  The L1 prices the rollup uses are snapshots of block.basefee and the blob base fee, refreshed with
  a lag of a few L2 slots, not live values.

Fee paid vs Fee Juice reserved (wallet defaults, aztec 6.0.0):
  paid      = billed gas x the block's fee per gas (priority fee 0 by default). DA fee per gas is 0.
  reserved  = gas limits x maxFeesPerGas, which the fee payer's balance must cover to be admitted.
              EmbeddedWallet: limits = 1.1 x simulated gas; maxFeesPerGas = worst predicted min fee
              (ManaUsageEstimate.Limit) x 1.5. A non-estimating BaseWallet declares the network's
              per-transaction maximum gas instead (txsLimits from node info), so it reserves far more.

Usage:
  python3 fee_estimate.py                 # live snapshot + table for the built-in measured cases
  python3 fee_estimate.py --gas 670079    # your own mana figure(s), DA gas optional as l2:da
  python3 fee_estimate.py --history 30    # also sample the fee per mana of 30 past mainnet blocks
  python3 fee_estimate.py --json          # machine-readable output

Endpoints (keyless, checked 2026-11-23; replace if they disappear):
  Aztec mainnet node: https://aztec-mainnet.drpc.org (dRPC free tier; node_getBlockHeader and
    node_getCheckpointedBlocks are paid-only there, node_getBlock works)
  Ethereum RPC: https://ethereum-rpc.publicnode.com, fallback https://1rpc.io/eth (latest state only;
    neither serves archive state without a key)
  Prices: api.coingecko.com simple/token_price and simple/price; coins.llama.fi; api.coinbase.com
"""

import argparse
import json
import math
import time
import urllib.request

UA = "generic-fee-estimator/1.0"
AZTEC_NODE = "https://aztec-mainnet.drpc.org"
ETH_RPCS = ["https://ethereum-rpc.publicnode.com", "https://1rpc.io/eth"]
FEE_ASSET_EXPECTED = "0xa27ec0006e59f245217ff08cd52a7e8b169e62d2"  # $AZTEC on L1 (checked on-chain below)

# Constants of v6 FeeLib.sol (aztec 6.0.0 l1-contracts).
L1_GAS_PER_CHECKPOINT_PROPOSED = 520_000
L1_GAS_PER_EPOCH_VERIFIED = 2_500_000
BLOBS_PER_CHECKPOINT = 3
BLOB_GAS_PER_BLOB = 2**17
MAGIC_MULT, MAGIC_DIV = 854_700_854, 100_000_000

# Measured 2026-11-23 on an aztec 6.0.0 local network (measure-gas.mjs): billed (L2 gas, DA gas).
# Sender: Schnorr account paying from its own Fee Juice, no teardown. Gas is network-independent.
MEASURED = [
    ("a  public transfer (Token.transfer_in_public) from a Schnorr account", 670_079, 256),
    ("b  deploy small forwarder: class + instance + public initializer", 912_713, 4_256),
    ("c  later instance of the published small forwarder class", 808_913, 896),
    ("d  later small instance + first forward call in one BatchCall", 927_116, 1_024),
    ("e  forward call on an existing small forwarder", 689_003, 256),
    ("b2 deploy big forwarder (2 immutables, forward + refund)", 1_010_888, 5_696),
    ("c2 later instance of the published big forwarder class", 907_088, 1_056),
    ("d2 later big instance + first forward in one BatchCall", 1_029_821, 1_184),
    ("e2 forward call on an existing big forwarder", 693_533, 256),
]

# 4-byte selectors (cast sig).
SEL = {
    "getManaMinFeeAt": "0x766d01b4",
    "getManaMinFeeComponentsAt": "0x11704430",
    "getL1FeesAt": "0x5f82401f",
    "getEthPerFeeAsset": "0x375fae1f",
    "getManaTarget": "0x3f47ad06",
    "getProvingCostPerManaInEth": "0x4eb4a4d6",
    "getProtocolFeeMargin": "0xa1fef9e5",
    "getEpochDuration": "0x5d3ea8f1",
    "getFeeAsset": "0x850bee35",
    "getPendingCheckpointNumber": "0x9891be8e",
    "getFeeHeader": "0x72c6c710",
    "UNDERLYING": "0xc5d664c6",
}


def post(url, payload, timeout=20):
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode(), headers={"content-type": "application/json", "user-agent": UA}
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def get(url, timeout=20):
    req = urllib.request.Request(url, headers={"user-agent": UA, "accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def aztec(method, params=()):
    r = post(AZTEC_NODE, {"jsonrpc": "2.0", "id": 1, "method": method, "params": list(params)})
    if "error" in r:
        raise RuntimeError(f"{method}: {r['error']}")
    return r["result"]


def eth(method, params=()):
    last = None
    for url in ETH_RPCS:
        try:
            r = post(url, {"jsonrpc": "2.0", "id": 1, "method": method, "params": list(params)})
            if "result" in r:
                return r["result"]
            last = r
        except Exception as e:  # try the next endpoint
            last = e
    raise RuntimeError(f"{method}: {last}")


def call(to, sel, *words):
    data = sel + "".join(f"{w:064x}" for w in words)
    out = eth("eth_call", [{"to": to, "data": data}, "latest"])[2:]
    return [int(out[i : i + 64], 16) for i in range(0, len(out), 64)]


def fake_exp(factor, num, den):
    i, out, acc = 1, 0, factor * den
    while acc > 0:
        out += acc
        acc = (acc * num) // (den * i)
        i += 1
    return out // den


def ceil_div(a, b):
    return -(-a // b)


def mana_min_fee(
    base_fee, blob_fee, mana_target, epoch_duration, proving_cost_eth, excess_mana, eth_per_fee_asset, margin_bps
):
    """Port of FeeLib.getManaMinFeeComponentsAt + summedMinFee. Returns (fee asset wei/mana, eth wei/mana, parts)."""
    seq = ceil_div(
        L1_GAS_PER_CHECKPOINT_PROPOSED * base_fee + BLOBS_PER_CHECKPOINT * BLOB_GAS_PER_BLOB * blob_fee, mana_target
    )
    prov = ceil_div(ceil_div(L1_GAS_PER_EPOCH_VERIFIED * base_fee, epoch_duration), mana_target) + proving_cost_eth
    total = seq + prov
    den = mana_target * MAGIC_MULT // MAGIC_DIV
    mult = fake_exp((10_000 + margin_bps) * 100_000, min(excess_mana, den * 100), den)
    protocol = total * mult // 1_000_000_000 - total
    fa = lambda v: ceil_div(v * 10**12, max(eth_per_fee_asset, 100))
    return (
        fa(seq) + fa(prov) + fa(protocol),
        total + protocol,
        {
            "sequencerEth": seq,
            "proverL1Eth": prov - proving_cost_eth,
            "provingCostEth": proving_cost_eth,
            "congestionMultiplier": mult / 1e9,
        },
    )


def prices():
    """AZTEC/USD and ETH/USD from keyless sources, first that answers wins; records which."""
    out = {}
    try:
        j = get(
            "https://api.coingecko.com/api/v3/simple/token_price/ethereum?contract_addresses="
            f"{FEE_ASSET_EXPECTED}&vs_currencies=usd,eth"
        )[FEE_ASSET_EXPECTED]
        out["aztecUsd"], out["aztecEthMarket"], out["aztecSrc"] = j["usd"], j.get("eth"), "coingecko"
    except Exception:
        try:
            j = get(f"https://coins.llama.fi/prices/current/ethereum:{FEE_ASSET_EXPECTED}")
            out["aztecUsd"], out["aztecSrc"] = j["coins"][f"ethereum:{FEE_ASSET_EXPECTED}"]["price"], "defillama"
        except Exception:
            out["aztecUsd"] = float(get("https://api.coinbase.com/v2/prices/AZTEC-USD/spot")["data"]["amount"])
            out["aztecSrc"] = "coinbase"
    try:
        out["ethUsd"], out["ethSrc"] = (
            get("https://api.coingecko.com/api/v3/simple/price?ids=ethereum&vs_currencies=usd")["ethereum"]["usd"],
            "coingecko",
        )
    except Exception:
        out["ethUsd"] = float(get("https://api.coinbase.com/v2/prices/ETH-USD/spot")["data"]["amount"])
        out["ethSrc"] = "coinbase"
    return out


def snapshot():
    info = aztec("node_getNodeInfo")
    l1 = info["l1ContractAddresses"]
    rollup, portal = l1["rollupAddress"], l1["feeJuicePortalAddress"]
    now = int(eth("eth_getBlockByNumber", ["latest", False])["timestamp"], 16)
    blk = eth("eth_getBlockByNumber", ["latest", False])
    s = {
        "utc": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()),
        "nodeVersion": info["nodeVersion"],
        "rollup": rollup,
        "txsLimits": info["txsLimits"]["gas"],
        "feeJuiceL1FromNode": l1["feeJuiceAddress"].lower(),
        "rollupFeeAsset": "0x%040x" % call(rollup, SEL["getFeeAsset"])[0],
        "portalUnderlying": "0x%040x" % call(portal, SEL["UNDERLYING"])[0],
        "currentMinFees": aztec("node_getCurrentMinFees"),
        "predicted": {e: aztec("node_getPredictedMinFees", [e]) for e in ("none", "target", "limit")},
        "l1BaseFeeLive": int(blk["baseFeePerGas"], 16),
        "l1BlobBaseFeeLive": int(eth("eth_blobBaseFee"), 16),
        "manaMinFeeAtNowFA": call(rollup, SEL["getManaMinFeeAt"], now, 1)[0],
        "manaMinFeeAtNowEth": call(rollup, SEL["getManaMinFeeAt"], now, 0)[0],
        "l1FeesUsedByRollup": dict(zip(("baseFee", "blobFee"), call(rollup, SEL["getL1FeesAt"], now))),
        "ethPerFeeAssetE12": call(rollup, SEL["getEthPerFeeAsset"])[0],
        "manaTarget": call(rollup, SEL["getManaTarget"])[0],
        "provingCostPerManaEth": call(rollup, SEL["getProvingCostPerManaInEth"])[0],
        "protocolFeeMarginBps": call(rollup, SEL["getProtocolFeeMargin"])[0],
        "epochDuration": call(rollup, SEL["getEpochDuration"])[0],
    }
    n = call(rollup, SEL["getPendingCheckpointNumber"])[0]
    h = call(rollup, SEL["getFeeHeader"], n)
    s["lastCheckpoint"] = {"number": n, "excessMana": h[0], "manaUsed": h[1]}
    s["prices"] = prices()
    return s


def history(samples):
    latest = aztec("node_getBlockNumber")
    rows = []
    for i in range(samples):
        b = max(1, round(1 + (latest - 1) * i / max(samples - 1, 1)))
        g = aztec("node_getBlock", [b])["header"]["globalVariables"]
        rows.append((b, int(g["timestamp"]), int(g["gasFees"]["feePerL2Gas"]), int(g["gasFees"]["feePerDaGas"])))
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--gas", nargs="*", help="mana figures, each L2 or L2:DA")
    ap.add_argument("--history", type=int, default=0, help="sample this many past mainnet blocks")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    s = snapshot()
    p = s["prices"]
    cur = int(s["currentMinFees"]["feePerL2Gas"])
    worst = max(int(f["feePerL2Gas"]) for f in s["predicted"]["limit"])
    da_fee = int(s["currentMinFees"]["feePerDaGas"])
    usd_per_fj = p["aztecUsd"]
    cases = (
        MEASURED
        if not a.gas
        else [(f"--gas {g}", int(g.split(":")[0]), int(g.split(":")[1]) if ":" in g else 0) for g in a.gas]
    )

    def row(label, l2, da, fee_per_l2):
        fj = (l2 * fee_per_l2 + da * da_fee) / 1e18
        return {"case": label, "mana": l2, "daGas": da, "feeJuice": fj, "usd": fj * usd_per_fj}

    table = [row(c, l2, da, cur) for c, l2, da in cases]
    reserve = [{"case": c, "embeddedWalletReserveFJ": math.ceil(l2 * 1.1) * worst * 1.5 / 1e18} for c, l2, da in cases]
    base_wallet_reserve = s["txsLimits"]["l2Gas"] * worst * 1.5 / 1e18

    # Bounds: re-run the formula with other L1 prices / congestion / margin, other inputs at today's values.
    lf = s["l1FeesUsedByRollup"]
    base = dict(
        base_fee=lf["baseFee"],
        blob_fee=lf["blobFee"],
        mana_target=s["manaTarget"],
        epoch_duration=s["epochDuration"],
        proving_cost_eth=s["provingCostPerManaEth"],
        excess_mana=0,
        eth_per_fee_asset=s["ethPerFeeAssetE12"],
        margin_bps=s["protocolFeeMarginBps"],
    )
    den = s["manaTarget"] * MAGIC_MULT // MAGIC_DIV
    scen = [
        ("today (rollup inputs)", {}),
        ("L1 base fee 2 gwei", {"base_fee": 2 * 10**9}),
        ("L1 base fee 10 gwei", {"base_fee": 10 * 10**9}),
        ("L1 base fee 50 gwei, blob fee 10 gwei", {"base_fee": 50 * 10**9, "blob_fee": 10 * 10**9}),
        ("congestion x2 (about 6 full checkpoints in a row)", {"excess_mana": round(den * math.log(2))}),
        ("congestion x10 (about 20 full checkpoints in a row)", {"excess_mana": round(den * math.log(10))}),
        ("protocol fee margin +50% (one governance step)", {"margin_bps": 5000}),
        ("provingCostPerMana x1.5 (one governance step)", {"proving_cost_eth": s["provingCostPerManaEth"] * 3 // 2}),
        (
            "provingCostPerMana x2/3 (one governance step down)",
            {"proving_cost_eth": s["provingCostPerManaEth"] * 2 // 3},
        ),
    ]
    bounds = []
    for name, over in scen:
        fa, eth_wei, parts = mana_min_fee(**{**base, **over})
        bounds.append(
            {
                "scenario": name,
                "feePerManaFJ": fa,
                "feePerManaEthWei": eth_wei,
                "usdPerMillionMana": fa * 1e6 / 1e18 * usd_per_fj,
                **parts,
            }
        )
    check, _, _ = mana_min_fee(**base)

    out = {
        "snapshot": s,
        "table": table,
        "reserve": reserve,
        "baseWalletNetworkMaxReserveFJ": base_wallet_reserve,
        "bounds": bounds,
        "formulaCheck": {"ported": check, "onchain": s["manaMinFeeAtNowFA"]},
    }
    if a.history:
        out["history"] = history(a.history)
    if a.json:
        print(json.dumps(out, indent=2, default=str))
        return

    print(f"Snapshot {s['utc']}  node {s['nodeVersion']}  rollup {s['rollup']}")
    ok = s["rollupFeeAsset"].lower() == s["portalUnderlying"].lower() == s["feeJuiceL1FromNode"] == FEE_ASSET_EXPECTED
    print(
        f"Fee asset: rollup.getFeeAsset {s['rollupFeeAsset']}, portal.UNDERLYING {s['portalUnderlying']}, "
        f"node {s['feeJuiceL1FromNode']}  -> {'all agree' if ok else 'MISMATCH, check before quoting'}"
    )
    print(
        f"L1 live: base fee {s['l1BaseFeeLive'] / 1e9:.3f} gwei, blob base fee {s['l1BlobBaseFeeLive'] / 1e9:.4f} gwei; "
        f"rollup uses base {lf['baseFee'] / 1e9:.3f} gwei, blob {lf['blobFee'] / 1e9:.4f} gwei"
    )
    print(
        f"Rollup: manaTarget {s['manaTarget']:,}, provingCostPerMana {s['provingCostPerManaEth']:,} wei ETH, "
        f"margin {s['protocolFeeMarginBps']} bps, ethPerFeeAsset {s['ethPerFeeAssetE12'] / 1e12:.3e} ETH/AZTEC, "
        f"last checkpoint mana used {s['lastCheckpoint']['manaUsed']:,} (excess {s['lastCheckpoint']['excessMana']:,})"
    )
    print(
        f"Fee per mana: current {cur:,} FJ-wei ({cur / 1e18:.3e} AZTEC), on-chain {s['manaMinFeeAtNowFA']:,}, "
        f"ported formula {check:,}; worst predicted (limit) {worst:,}; DA fee per gas {da_fee}"
    )
    print(
        f"Prices: AZTEC ${p['aztecUsd']} ({p['aztecSrc']}), ETH ${p['ethUsd']} ({p['ethSrc']}); "
        f"market ETH/AZTEC {p.get('aztecEthMarket')} vs rollup oracle {s['ethPerFeeAssetE12'] / 1e12:.3e}"
    )
    print(
        f"USD per mana via AZTEC price {cur / 1e18 * usd_per_fj:.3e}; via ETH cost {s['manaMinFeeAtNowEth'] / 1e18 * p['ethUsd']:.3e}"
    )
    print("\nCase | mana | DA gas | Fee Juice (AZTEC) | USD | EmbeddedWallet reserve (AZTEC)")
    for t, r in zip(table, reserve):
        print(
            f"{t['case']} | {t['mana']:,} | {t['daGas']:,} | {t['feeJuice']:.4f} | ${t['usd']:.5f} | {r['embeddedWalletReserveFJ']:.4f}"
        )
    print(
        f"\nNon-estimating BaseWallet reserve (network max {s['txsLimits']['l2Gas']:,} mana): "
        f"{base_wallet_reserve:.2f} AZTEC = ${base_wallet_reserve * usd_per_fj:.3f}"
    )
    print("\nScenario | fee per mana (AZTEC) | USD per 1M mana | congestion x")
    for b in bounds:
        print(
            f"{b['scenario']} | {b['feePerManaFJ'] / 1e18:.3e} | ${b['usdPerMillionMana']:.4f} | {b['congestionMultiplier']:.2f}"
        )
    if a.history:
        print("\nBlock | UTC | fee per mana (AZTEC) | DA fee")
        for b, ts, l2, da in out["history"]:
            print(f"{b} | {time.strftime('%Y-%m-%d %H:%M', time.gmtime(ts))} | {l2 / 1e18:.3e} | {da}")
        fees = sorted(r[2] for r in out["history"])
        q = lambda f: fees[min(len(fees) - 1, int(f * len(fees)))] / 1e18
        print(
            f"History summary over {len(fees)} blocks: min {fees[0] / 1e18:.3e}, median {q(0.5):.3e}, "
            f"p90 {q(0.9):.3e}, max {fees[-1] / 1e18:.3e} AZTEC per mana"
        )


if __name__ == "__main__":
    main()
