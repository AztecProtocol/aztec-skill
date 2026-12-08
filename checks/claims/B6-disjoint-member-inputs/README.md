B6: members of a group address (keys shared) spend only notes whose member field is theirs, so concurrent spends from two PXEs both land; control spend_any (largest of group) collides. Run: aztec compile --package group_purse; aztec-nargo test --oracle-resolver http://127.0.0.1:8453 --package group_purse_tests (own TXE); local network: ../_harness/run.sh check.mjs

Backs, in the skill body (`skills/aztec-v6/references/full-skill.md`): §5.4 "The decision graph"; §5.3 "Actors and permutations: who reads, who writes, who nullifies".
