B8: a payee derives and registers a keyed, initializerless ReceiveEscrow; a payer in another PXE makes an ordinary private transfer to its address; the payee's PXE finds and sweeps it. Run: compile contract/, then ../_harness/run.sh check.mjs against a local network.

Backs, in the skill body (`skills/aztec-v6/references/full-skill.md`): §7.9 "Escrow account contracts with shared keys"; §7.5 "Payments: payment links, payment requests and pulls".
