B29: compares storage slots of two contract versions whose public structs gain one field (PublicMutable and PublicImmutable of a Field struct, and of a small-typed struct). Run: aztec compile --package layout_v2; touch v3/src/main.nr; aztec compile --package layout_v3; python3 -I slots.py

Backs, in the skill body (`skills/aztec-v6/references/full-skill.md`): §5.26 "Packing public state"; §14.9 "Upgrade-safe storage layout and initialisation".
