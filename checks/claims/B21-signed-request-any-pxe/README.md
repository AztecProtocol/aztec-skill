B21: an initializerless account's owner signs a TxExecutionRequest; a second PXE with only the instance and signing public key proves and sends it; controls for a wrong key, a witness for another payload, and a call that needs the account's keys. Run: ../_harness/run.sh check.mjs against a local network.

Backs, in the skill body (`skills/aztec-v6/references/full-skill.md`): §16.1 "Account contracts and entrypoints"; §16.3 "Transaction authorisation: what a signature binds, replay, cancel and fee bump".
