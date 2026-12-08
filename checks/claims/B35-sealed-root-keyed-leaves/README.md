B35: sealed-root allowlist with leaves H(DOM, item, per-item secret): a listed caller proves membership in private with its own secret; wrong secret, other caller, and early use fail; an observer without the secret cannot match a known address (control: unkeyed leaves can). Run: aztec compile --package sealed_allowlist; aztec-nargo test --oracle-resolver http://127.0.0.1:8452 --package sealed_allowlist_tests

Backs, in the skill body (`skills/aztec-v6/references/full-skill.md`): §5.16 "Allowlists, denylists and freezing users checked in private: the listing race".
