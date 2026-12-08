B36: gate counts for the pieces of the subdividable-claims designs (claims that can be split into fractions,
§7.10 of the skill). Not a product contract: each function isolates one cost
(fraction-note split, fraction redeem, one nullifier non-membership proof at the anchor, one depth-10 Poseidon2 Merkle
path) next to an empty baseline function. Static app-circuit gates only; kernels are not included.

Run: cd contract && ~/.aztec/current/bin/aztec compile && ~/.aztec/current/bin/aztec profile gates target
Result (aztec 6.0.0, aztec-nr v6.0.0, 2026-11-30): results-gates-2026-11-30.txt

Backs, in the skill body (`skills/aztec-v6/references/full-skill.md`): §7.10 "Claimable notes: setting value aside inside the token".
