B12: a recipient registers one arbitrary tagging secret per sender; each sender's PXE hook returns it; checks discovery without a handshake, removal with removeTaggingSecretSource, and equal tags when two senders share one secret. Run: ../_harness/run.sh check.mjs against a local network.

Backs, in the skill body (`skills/aztec-v6/references/full-skill.md`): §8.10 "Finding the message: tags, handshakes and the HandshakeRegistry"; §8.2 "The private-log decision graph"; §8.6 "Offchain delivery and transport".
