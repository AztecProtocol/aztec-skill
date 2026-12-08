# Build checks

Small Aztec v6 projects that ran claims in the skill on a real toolchain: a local network, a TXE, or plain `nargo test`. The skill marks such claims with run markers such as "run on a v6.0.0 local network" or "TXE-run at v6.0.0". A build check shows that something runs as described; it never shows that a design is good.

They need the Aztec toolchain and print results for a person to read; they are not part of `tools/check-all.sh`. Why they exist, their state, and how to re-pin them to a new Aztec release: [../README.md](../README.md). Every `Nargo.toml` pins aztec-nr from [aztec-labs-eng/aztec-node](https://github.com/aztec-labs-eng/aztec-node) tag v6.0.0, and the checks ran with `aztec` 6.0.0.

## Running a check

Each check's README gives its exact commands. The three kinds:

- Local-network checks (`check.mjs`): start `aztec start --local-network` (with a short `TMPDIR`, such as `/tmp/bc`), compile the check's contract if it has one (`cd <check>/contract && aztec compile`), then run `checks/claims/_harness/run.sh checks/claims/<check>/check.mjs`.
- TXE checks: start a TXE (`aztec start --txe --port 8452`), compile the contract crate, then `aztec-nargo test --oracle-resolver http://127.0.0.1:8452 --package <tests crate>`.
- Plain Noir checks: `nargo test` in the check's directory.

`_harness/` holds the shared local-network helpers.

## The PrivateFPC used by B13, B14 and B15

B13 to B15 use the PrivateFPC, the contract of the wFJ FPC (§10.5 of the skill). It is not copied into this repository. Fetch it before running those checks:

```
bash checks/claims/fetch-private-fee-juice.sh
cd checks/claims/_vendor/private-fee-juice && aztec compile
```

The script downloads [alejoamiras/ecosystem-tooling](https://github.com/alejoamiras/ecosystem-tooling) at commit `825d69621d77bc79f68cdad78380fb8ee9959cb7` (its `packages/private-fee-juice` is unchanged since that repository's tag v6.0.0) into the git-ignored `_vendor/private-fee-juice/`, makes the two changes the checks ran with (it drops the in-crate test module, and points the aztec-nr dependencies at aztec-node tag v6.0.0, which is byte-identical to the aztec-nr v6.0.0 copy the package pins), and checks the result against SHA-256 sums.

Licence: that package is under the MIT License (Copyright (c) 2025 Wonderland; the repository's root licence adds Copyright (c) 2026 Alejo Amiras). MIT allows copying and redistribution with the copyright and permission notice; the script copies the package's `LICENSE` beside the fetched code.

## Which skill section each check backs

Section numbers and titles are those of `skills/aztec-v6/references/full-skill.md` when this table was written. If a number has moved, grep `skills/aztec-v6/references/CONTENTS.md` for the title given in the check's README. B32 to B34 were source reads with no project, so they have no folder.

| Check | Skill sections |
|---|---|
| [B1](B1-hidden-sender-direct-call/) | §4.3 |
| [B2](B2-note-held-position-id/) | §4.4 |
| [B3](B3-token-bucket-floor-u64/) | §5.15 |
| [B4](B4-keyless-handover-sets/) | §5.4, §5.8 |
| [B5](B5-owner-claim-issuer-root/) | §5.9, §5.4 |
| [B6](B6-disjoint-member-inputs/) | §5.4, §5.3 |
| [B7](B7-l1-price-feed-relay/) | §11.8 |
| [B8](B8-receive-only-keyed-address/) | §7.9, §7.5 |
| [B9](B9-escrow-held-proceeds/) | §7.12 |
| [B10](B10-preproven-transfer-handoff/) | §7.8 |
| [B11](B11-cold-fallback-key/) | §15.1 |
| [B12](B12-per-sender-arbitrary-secret/) | §8.10, §8.2, §8.6 |
| [B13](B13-privatefpc-credit-only-cold-start/) | §10.5 |
| [B14](B14-privatefpc-pays-account-deploy/) | §10.5 |
| [B15](B15-fee-cap-before-privatefpc/) | §10.9, §10.8 |
| [B16](B16-rundeployment-register-private-init/) | §14.1 |
| [B17](B17-batchcall-deploy-and-link/) | §14.1 |
| [B18](B18-jit-publication-upgradeable-account/) | §14.8 |
| [B19](B19-private-kill-switch/) | §18.21, §5.10 |
| [B20](B20-private-spending-limit-account/) | §16.6 |
| [B21](B21-signed-request-any-pxe/) | §16.1, §16.3 |
| [B22](B22-local-proven-withdrawal/) | §18.10, §11.1 |
| [B23](B23-two-pxes-one-account/) | §18.1 |
| [B24](B24-ecdsak-personal-sign/) | §16.1 |
| [B25](B25-app-call-cost-pow2/) | §13.6, §13.15 |
| [B26](B26-groth16-in-contract/) | §12.2 |
| [B27](B27-gas-buckets-no-refund-fpc/) | §10.6 |
| [B28](B28-parallel-pxe-proving-memory/) | §20.3, §13.6 |
| [B29](B29-packed-struct-slots/) | §5.26, §14.9 |
| [B30](B30-private-context-inputs/) | §16.3 |
| [B31](B31-direct-build-no-version-stamp/) | §19.4, §19.5 |
| [B35](B35-sealed-root-keyed-leaves/) | §5.16 |
| [B36](B36-fraction-claims-gates/) | §7.10 |
| [B37](B37-encrypted-private-completion/) | §5.11, §7.5 |
