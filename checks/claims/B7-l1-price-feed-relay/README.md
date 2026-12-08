B7: an L1 mock feed and portal (l1/, forge build) relay a price by L1-to-L2 message to an L2 oracle that stores it in DelayedPublicMutable; controls for non-portal, forged, replayed and stale messages. Run: forge build in l1/, aztec compile in contract/, then ../_harness/run.sh check.mjs against a local network.

Backs, in the skill body (`skills/aztec-v6/references/full-skill.md`): §11.8 "Data from L1: messages and storage proofs".
