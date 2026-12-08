# Fetch prune / invalidation / proposal / proof events for one rollup into a compact JSON file.
import json
import os
import sys

sys.path.insert(0, sys.argv[1])
from rpc import call, logs

net, addr, frm, out = sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5]
T = {
    "0x87b648c33767e23535e6c734a1481b16497c497f7774860fb34ab0e7e876153d": "BlockInvalidated",
    "0x4271377505594adadc599508fc7e64ce82bfc79e5040857399a7cd1159e1353f": "CheckpointInvalidated",
    "0x6ff492bf2b4ca1b93a175167d14b3e46085b935cab3f39ca94013000799b93a0": "CheckpointProposed",
    "0x168961dee9ef2afbe81371a43cbdf228855aa3ab75fd04e868ed704c49879763": "CheckpointProposedV3",
    "0x9ad613a7ff46b97e0f732b31118d43f39c9ca017bed1efe739b70b0625383589": "L2BlockProposed",
    "0x034dd13d657aeb14f8dec7291c4a8ddb3b20d40cf2412714e72f97f19c735609": "L2ProofVerified",
    "0xc78a70f3b27748d5fa327f6a3c1104b9b007d6a80d20c41f7c0dc4543fbdbdcd": "PrunedPending",
}
head = int(call(net, "eth_blockNumber", []), 16)
rows = []
chunk = int(os.environ.get("CHUNK", "50000"))
a = frm
while a <= head:
    b = min(a + chunk - 1, head)
    ls = logs(net, addr, a, b, [list(T)], chunk=chunk)
    for l in ls:
        name = T[l["topics"][0]]
        r = {
            "ev": name,
            "bn": int(l["blockNumber"], 16),
            "ts": int(l.get("blockTimestamp", "0x0"), 16),
            "tx": l["transactionHash"],
            "li": int(l["logIndex"], 16),
        }
        if name == "PrunedPending":
            d = l["data"][2:]
            r["proven"] = int(d[:64], 16)
            r["pending"] = int(d[64:128], 16)
        else:
            r["n"] = int(l["topics"][1], 16)
        if name == "L2ProofVerified":
            r["prover"] = "0x" + l["topics"][2][-40:]
        rows.append(r)
    print(net, addr, a, b, len(ls), file=sys.stderr, flush=True)
    a = b + 1
json.dump({"net": net, "addr": addr, "from": frm, "head": head, "rows": rows}, open(out, "w"))
