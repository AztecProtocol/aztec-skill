B5: the owner claims against an issuer's Merkle root (PublicImmutable): membership proof, SingleUseClaim keyed by (allocation, owner), owner's own PrivateMutable balance (initialize_or_replace); PrivateImmutable variant. Run: aztec compile --package issuer_claim; aztec-nargo test --oracle-resolver http://127.0.0.1:8453 --package issuer_claim_tests (own TXE)

Backs, in the skill body (`skills/aztec-v6/references/full-skill.md`): §5.9 "Creating private state for someone else"; §5.4 "The decision graph".
