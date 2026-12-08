# B37 encrypted private completion

**Status: ok.** Ran end to end on an Aztec 6.0.0 local network using two ephemeral PXEs with client proving disabled. The payee spent the completed note into their ordinary private balance. Both replay attempts were rejected. The commands and exact results are below. The PXE settings are in `check.mjs:95–101` and `../_harness/common.mjs:12–21`.

## Contract and discovery

1. The payee generates random request material and an independent Grumpkin keypair. The private `create_request` commits to the caller's address and randomness and emits a validity nullifier binding that commitment to the designated payer and one-time public key. The payee retains the randomness and secret key. The simulated offchain handoff serializes exactly the commitment and public key. The payer's PXE receives no payee address or secret in that handoff. See `contract/src/main.nr:12–18,72–80` and `check.mjs:113–133`.
2. Private `complete` checks the settled validity nullifier, debits the caller's `BalanceSet`, and emits both a single-use completion nullifier and a custom note hash on `[commitment, amount, salt]`. The fresh secret salt prevents testing guesses about the amount against the mined hash using the request alone. The function encrypts `[amount, salt, commitment]` using Aztec.nr's Grumpkin ECDH and authenticated Poseidon2 encryption. The seven-field log contains the siloed tag, two coordinates of the **payer's ephemeral public key**, and four ciphertext fields. The one-time recipient key stays in the offchain handoff and private inputs. See `contract/src/main.nr:20–22,82–110` and the v6 sources `noir-projects/aztec-nr/aztec/src/keys/ecdh_shared_secret.nr:16–28`, `noir-projects/aztec-nr/aztec/src/messages/encryption/poseidon2.nr:25–34,55–76`, and `yarn-project/stdlib/src/hash/hash.ts:133–135`.
3. The payee queries the node by the siloed tag and decrypts locally. The harness checks that a random wrong key fails authentication. It then reconstructs the mined note hash and nonce from the decrypted fields and transaction effects. Private `spend` reconstructs the owner commitment from the caller, proves settled note membership, nullifies the payment note with the caller's app nullifier key, and credits that caller's ordinary private balance. See `check.mjs:21–53,146–166` and `contract/src/main.nr:113–126`.

## Reproduce

From the repository root, start the node in a separate terminal.

```zsh
d=checks/claims/B37-encrypted-private-completion
mkdir -p /tmp/b37
TMPDIR=/tmp/b37 ~/.aztec/current/bin/aztec start --local-network > "$d/local-network.log" 2>&1
```

In the second terminal, run the build and check. Both Aztec.nr dependencies are pinned to v6.0.0 in `contract/Nargo.toml:7–8`.

```zsh
cd checks/claims/B37-encrypted-private-completion
set -o pipefail
~/.aztec/current/bin/aztec --version
rg -o 'Aztec Server listening on port 8080' local-network.log
(cd contract && TMPDIR=/tmp/b37 ~/.aztec/current/bin/aztec compile 2>&1 | tee ../compile.log)
node --check check.mjs
LOG_LEVEL=warn TMPDIR=/tmp/b37 ../_harness/run.sh check.mjs 2>&1 | tee check.log
rg '^B37' check.log
```

Version, readiness, and compile output excerpts, respectively.

```text
6.0.0
Aztec Server listening on port 8080
Successfully processed: target/encrypted_completion-EncryptedCompletion.json -> target/encrypted_completion-EncryptedCompletion.json (mem: 260.07 MiB)
Compilation complete!
```

The harness exited with code 0. The SDK logged `[cause]: { code: -32702, message: 'Invalid tx: Existing nullifier' }` for each expected replay rejection. The double-completion attempt used the same request with `amount + 1` and both balances matched the post-payment balances. See `check.mjs:158–166`.

```text
B37 request settled block=14 privateLogs=0 publicLogs=0 noteHashes=0 payeeAddressHits=0
B37 completion settled block=15 payerDebited=true completionNullifier=true
B37 effects noteHashes=2 nullifiers=4 privateLogFields=16,7 publicLogs=0 contractClassLogs=0 l2ToL1Msgs=0 publicDataWrites=1
B37 plaintext scan effectBytes=1363 blobFields=36 amountHits=0 payeeAddressHits=0 positiveControl=passed
B37 payee discovery tagMatch=true wrongKeyRejected=true decryptedAmount=true minedNoteMatch=true
B37 payee spend settled block=16 creditedPrivateBalance=true
B37 double completion rejected balancesUnchanged=true error=Invalid tx: Existing nullifier
B37 double spend rejected payeeBalanceUnchanged=true
B37 PASS
```

The scan reads the mined `TxEffect` from `node.getTxEffect` and searches its entire binary serialization and blob-field encoding. Together these include all log types, note hashes, nullifiers, L2-to-L1 message hashes, public data writes, revert status, fee, and transaction hash. The scan checks both byte orders of the 32-byte amount and address fields, both byte orders of the 16-byte amount, and the amount's decimal text. The positive control injects the packed amount and address and detects both. See `check.mjs:55–92,134–144` and v6 `yarn-project/stdlib/src/tx/tx_effect.ts:138–150,248–250,256–287`.

## Observable information and limits

- The payer chooses and knows the amount. The payee recovers it from the log with the one-time secret. The test process holds both roles' data for assertions. Each role uses its own PXE, and the payee uses a fresh account and the local SponsoredFPC. See `check.mjs:95–111,113–149`.
- Observers see block timing, fees, effect counts, and log lengths. In this run the 16-field change log and distinctive seven-field completion log accompanied two note hashes, four nullifiers, and one public data write. Balance-note selection and whether change is needed can affect the count. See the exact effects line above, v6 `yarn-project/stdlib/src/tx/tx_effect.ts:48–80,256–287`, and `noir-projects/aztec-nr/balance-set/src/balance_set.nr:50–93`.
- Anyone who obtains the offchain request and knows the app address can derive the completion tag and nullifier and identify the payment transaction. With the designated payer address they can also derive the creation marker. The node providing tag lookup sees which tag the payee client queried. See `contract/src/main.nr:16–18,76–79,92–93,107–110` and `check.mjs:33–36,137–140`.
- The scan checks concrete encodings in a mined transaction. The privacy design depends on fresh randomness and the encryption scheme. It uses the existing field-native Poseidon2 encryption helper, whose v6 source flags its shorter security track record compared with AES. See `contract/src/main.nr:96–106` and v6 `noir-projects/aztec-nr/aztec/src/messages/encryption/poseidon2.nr:8–25`.

## v6 obstacles

- Stock `UintNote.complete_from_private` writes `[storage_slot, value]` directly to a private log. The raw private-log API broadcasts the supplied fields. B37 builds its own completion note and encrypts before emitting. The stock earlier-block constraint fits this flow, so B37 keeps a settled validity read and waits for creation to mine. The request marker also binds the encryption key. See v6 `noir-projects/aztec-nr/uint-note/src/uint_note.nr:218–242`, `noir-projects/aztec-nr/aztec/src/context/private_context.nr:914–925`, and `contract/src/main.nr:72–110`.
- In v6 a mined note's nonce index need not match its position in the final effects array. Discovery tries the protocol's full index range against the mined hashes. See v6 `noir-projects/aztec-nr/aztec/src/messages/discovery/nonce_discovery.nr:62–77` and `check.mjs:43–52`.
- The initial compiler invocation rejected an unannotated helper inside the contract with `Function partial_commitment must be marked as either #[external(...)], #[internal(...)], or #[test]`. The hash helpers now live in a regular Noir module. See v6 `noir-projects/aztec-nr/aztec/src/macros/aztec.nr:348` and `contract/src/main.nr:3–23`.
- Compilation reported `bug: Brillig function call isn't properly covered by a manual constraint` at dependency call sites, including the public-key hint and key-validation lookup. It still exited successfully and generated verification keys. The dependency sources show the address recomputation and the validation request handed to the kernel. See v6 `noir-projects/aztec-nr/aztec/src/keys/getters/mod.nr:25–30` and `noir-projects/aztec-nr/aztec/src/context/private_context.nr:820–837`. This run used the local harness's proving-disabled mode.
- The first replay assertion expected different error wording. The node rejected the replay with `Invalid tx: Existing nullifier`. The final harness asserts that exact error and passes. See v6 `yarn-project/stdlib/src/tx/validator/error_texts.ts:15–17` and `check.mjs:158–167`.

Backs, in the skill body (`skills/aztec-v6/references/full-skill.md`): §5.11 "Partial notes"; §7.5 "Payments: payment links, payment requests and pulls".
