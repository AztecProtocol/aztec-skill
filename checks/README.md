# Checks of the skill's claims

This folder holds the parts of the repository that test whether what the skill says is still true of Aztec's code: the claim checks (`claims/`) and the measurement rigs (`rigs/`). The repository's other checks (`tools/check-all.sh`, run in CI) test the skill's structure, such as section links, the section map and the decision graphs, not its facts.

## Claim checks (`claims/`)

**What they were for.** The claim checks were made on 2026-11-30, during an audit of the skill's recommendations. Each one is a small project that compiled or ran one claim the skill makes, on Aztec v6.0.0: on a local network (`check.mjs`), in a TXE, or as plain Noir (`nargo test`). The results corrected some lines of the skill and confirmed others. Where a check ran a claim, the skill says so with a run marker such as "run on a v6.0.0 local network" or "TXE-run at v6.0.0". There are 34 projects, B1 to B31 and B35 to B37; B32 to B34 were source reads with no project, so they have no folder. Each check's README says what it ran, what it found, and which skill sections it backs; `claims/README.md` has the table.

**Why they still exist.** They are the only part of the repository that tests the skill's facts against running code. Without them, a claim marked "run at v6.0.0" could not be re-run by anyone else, and a change in a later Aztec release would go unnoticed until a reader hit it.

**What they will be used for.** They are a migration aid. When Aztec ships a new v6 release (v6.1, v6.2 and later), re-pin the checks to its tag with `repin.py`, re-run them, and treat every failure or changed result as a pointer to a skill line to re-check. They are run by hand, not in CI, because each one needs the Aztec toolchain and most need a running local network or TXE.

**Their state.** They are not maintained between migrations. Every check was last run at Aztec v6.0.0 (`aztec` 6.0.0, aztec-nr from aztec-labs-eng/aztec-node tag v6.0.0); no check's README records a run at v6.1.0. A check shows that something runs as described, never that a design is good.

## Re-pinning to a new Aztec release

```
python3 checks/repin.py --tag v6.1.0            # dry run: lists every pin that would change
python3 checks/repin.py --tag v6.1.0 --verify   # also asks each repository whether it has the tag (needs network)
python3 checks/repin.py --tag v6.1.0 --write    # applies the changes
```

`repin.py` changes the `tag` of every Nargo.toml dependency on an Aztec repository (aztec-labs-eng/aztec-node and aztec-nr, AztecProtocol/aztec-packages, aztec-nr and aztec-standards), and any `@aztec/...` or `@aztec-labs/...` version in a package.json. Pins on other repositories (noir-lang libraries, groth16-verifier) are listed and left for you to move by hand. Version numbers in comments and READMEs record what was run, so the script leaves them alone: update them when you re-run a check. The JavaScript checks import the packages of the installed `aztec` toolchain, so for them the pin is the toolchain version you install. `--verify` matters: a dependency's repository may not have the new tag yet (on 2026-12-06, AztecProtocol/aztec-standards had no v6.1.0 tag while aztec-node and aztec-nr did).

For B13 to B15, run `claims/fetch-private-fee-juice.sh` first and `repin.py` after it: the fetch script checks the fetched copy against SHA-256 sums taken at v6.0.0, and `repin.py` then re-pins the copy in `claims/_vendor/`.

The script has unit tests: `python3 checks/tests/test_repin.py`.

## Running a check

See `claims/README.md` for the three kinds of check and their commands, and each check's README for its exact steps and expected output.

## Measurement rigs (`rigs/`)

**What they were for.** Each rig measured numbers that the skill or its shipped scripts use:

- `fee-estimate-rig/`: the gas of deploying and calling small contracts on a v6.0.0 local network (2026-11-23), behind the measured cases in `skills/aztec-v6/scripts/fee_estimate.py`.
- `public-state-layout-rig/`: the pack and unpack gas and the gate counts behind the constants in `public_state_layout.py` (the script's comments give the toolchain each was measured on; the gate counts predate v6), with the script's earlier README and an example output.
- `private-note-layout-rig/`: the earlier README and an example output of `private_note_layout.py`; it holds no measurement script.
- `l1-prune-survey/`: a survey of live Aztec rollups' L1 events (2026-11-21 and 2026-11-23), behind the skill's figures on L1 prunes and missed slots. It reads public L1 data, so it is not pinned to an Aztec version.

**Why they still exist.** They are how those numbers can be measured again, rather than taken on trust.

**What they will be used for.** After an Aztec release that changes gas, gate counts or the network's behaviour, re-run the matching rig (for `fee-estimate-rig`, re-pin its Nargo.toml files with `repin.py` first) and update the constants and the skill lines that quote them. They are run by hand and are not maintained between such re-measurements; the dated output files show when each was last run.
