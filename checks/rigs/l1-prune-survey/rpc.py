import json
import time
import urllib.request

URL = {"mainnet": "https://mainnet.gateway.tenderly.co", "sepolia": "https://sepolia.gateway.tenderly.co"}


def call(net, method, params, tries=5):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    for i in range(tries):
        try:
            req = urllib.request.Request(
                URL[net], data=body, headers={"Content-Type": "application/json", "User-Agent": "l1-log-survey/0.1"}
            )
            r = json.load(urllib.request.urlopen(req, timeout=120))
            if "error" in r:
                raise RuntimeError(r["error"])
            return r["result"]
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(2 * (i + 1))


def logs(net, addr, frm, to, topics=None, chunk=500000):
    out = []
    a = frm
    while a <= to:
        b = min(a + chunk - 1, to)
        try:
            res = call(
                net,
                "eth_getLogs",
                [{"address": addr, "fromBlock": hex(a), "toBlock": hex(b), **({"topics": topics} if topics else {})}],
            )
        except Exception:
            if chunk > 5000:
                chunk //= 4
                continue
            raise
        out += res
        a = b + 1
    return out
