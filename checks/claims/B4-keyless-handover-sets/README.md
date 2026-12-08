B4: keyless hand-over built on Owned<PrivateSet> plus a flag nullifier, in a contract deployed with no keys (TXE). Run: aztec compile --package handover; start a TXE (aztec start --txe --port 8452); aztec-nargo test --oracle-resolver http://127.0.0.1:8452 --package handover_tests
Local network (three PXEs): after the compile above, ../_harness/run.sh check.mjs against aztec start --local-network.

Backs, in the skill body (`skills/aztec-v6/references/full-skill.md`): §5.4 "The decision graph"; §5.8 "Maps of owned state: `Map`, `Owned` and the baton map".
