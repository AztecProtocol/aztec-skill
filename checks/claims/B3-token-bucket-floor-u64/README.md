B3: the token-bucket floor anchor - interval*(burst-1) in u64 (unguarded fails on underflow, guarded returns 0) and in Field (wraps); plain Noir, no Aztec. Run: nargo test

Backs, in the skill body (`skills/aztec-v6/references/full-skill.md`): §5.15 "Rate limiting".
