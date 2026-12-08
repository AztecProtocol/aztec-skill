B19: a private one-way kill switch: pause() emits a contract nullifier; guarded functions prove it absent at their anchor (assert_nullifier_did_not_exist_by) and cap expiry at anchor + lag (TXE; expiry read, not enforced). Run: aztec compile --package kill_switch; aztec-nargo test --oracle-resolver http://127.0.0.1:8453 --package kill_switch_tests (own TXE)

Backs, in the skill body (`skills/aztec-v6/references/full-skill.md`): §18.21 "Running a live app: monitoring, pausing, incidents"; §5.10 "Storing state in nullifiers".
