B10: the payer proves a private transfer without sending it, serialises the Tx, and a separate process submits it later; controls for resubmission, expiry (short cap plus a 700 s warp), a fee cap below the current minimum, and the payer spending first. Run: aztec compile in contract/, then ../_harness/run.sh check.mjs against a local network.

Backs, in the skill body (`skills/aztec-v6/references/full-skill.md`): §7.8 "Letting someone else spend your notes".
