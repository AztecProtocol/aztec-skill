import datetime
import sys

sys.path.insert(0, sys.argv[1])
from rpc import call, logs

for net, reg in [
    ("mainnet", "0x35b22e09ee0390539439e24f06da43d83f90e298"),
    ("sepolia", "0xA0BFb1B494FB49041e5c6e8c2C1BE09cD171c6Ba"),
]:
    head = int(call(net, "eth_blockNumber", []), 16)
    ls = logs(
        net,
        reg,
        0 if net == "sepolia" else 22000000,
        head,
        ["0x951289a79f98b55e6ccfa01a51f56b8a69c666094f84f69ba036b53af644d848"],
    )
    for l in ls:
        ts = int(l.get("blockTimestamp", "0x0"), 16)
        print(
            net,
            int(l["blockNumber"], 16),
            datetime.datetime.utcfromtimestamp(ts).isoformat(),
            "0x" + l["topics"][1][-40:],
            int(l["topics"][2], 16),
            l["transactionHash"],
        )
    print(net, "head", head)
