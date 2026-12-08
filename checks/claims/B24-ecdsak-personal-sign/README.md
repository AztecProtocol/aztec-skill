B24: a stock EcdsaKAccount accepts the stock signer and viem sign over sha256(hash) but rejects viem personal_sign (EIP-191); a variant (contract/, stock contract with keccak256 over the EIP-191 prefix) accepts personal_sign and rejects the stock signer. Run: aztec compile in contract/, then ../_harness/run.sh check.mjs against a local network.

Backs, in the skill body (`skills/aztec-v6/references/full-skill.md`): §16.1 "Account contracts and entrypoints".
