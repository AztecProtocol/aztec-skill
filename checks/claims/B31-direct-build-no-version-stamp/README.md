B31: which build paths stamp aztec_version into the raw artifact: aztec-nargo compile, then aztec-bb aztec_process -i, then a later aztec compile (all unstamped) against rm -rf target && aztec compile (stamped). Run: TMPDIR=/tmp/bca ./run.sh

Backs, in the skill body (`skills/aztec-v6/references/full-skill.md`): §19.4 "Toolchain: installing, pinning and compiling"; §19.5 "The contract artifact: what `aztec compile` writes".
