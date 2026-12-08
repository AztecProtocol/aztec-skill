B26: groth16-verifier v0.1.0 (fixed and runtime key) inside Aztec private functions: gate counts with aztec profile gates, and a local-network run of the saved test proof with a negated-proof control. Compile contract/, run python3 -I vector_to_json.py <v0.1.0 checkout> > vectors.json, then ../_harness/run.sh check.mjs (PROVE=1 for proof timing).

Backs, in the skill body (`skills/aztec-v6/references/full-skill.md`): §12.2 "Proofs from other systems (Groth16, circom, PLONK), and aggregated proofs".
