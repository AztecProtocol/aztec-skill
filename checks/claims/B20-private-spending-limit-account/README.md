B20: the core of a private-only spending-limit account: the entrypoint replaces its own 'spent this window' note, takes the window from the anchor timestamp and caps expiry at the window end (TXE; signature, fee and payload execution left out). Run: aztec compile --package limit_account; aztec-nargo test --oracle-resolver http://127.0.0.1:8453 --package limit_account_tests (own TXE)

Backs, in the skill body (`skills/aztec-v6/references/full-skill.md`): §16.6 "Policy accounts for hot service keys".
