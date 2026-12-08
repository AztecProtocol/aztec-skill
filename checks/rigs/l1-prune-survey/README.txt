L1 prune / invalidation survey for Aztec rollup instances (behind the figures in §18.11 of the skill).
Data source: Tenderly public gateways (mainnet.gateway.tenderly.co, sepolia.gateway.tenderly.co), keyless eth_getLogs.
  python3 -I registry.py <this dir>          # rollup instances from the Registry's CanonicalRollupUpdated events
  python3 -I fetch.py <this dir> <net> <rollup> <fromBlock> <out.json>   # proposal/proof/prune/invalidation logs
  python3 -I analyze.py <out.json> <rollup genesis time>                  # prunes, invalidations, missed slots, proof latency
  all.sh <dir> runs fetch.py for every instance (start block = genesis time back-computed at 12 s per L1 block, minus 30000).
Genesis time: cast call <rollup> 'getGenesisTime()(uint256)'.
output-2026-11-21.txt is the analyze.py output that §18.11 of the skill quotes.
missed_runs_gas.py: empty-slot run lengths and empty-slot rate by L1 base fee (§18.11 of the skill, 2026-11-23); output-missed-runs-gas-2026-11-23.txt is its output.
