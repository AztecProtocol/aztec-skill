# Bibliography tools

The skill cites its sources with markers such as `[N37]` or `[N37:674-687]` in `skills/aztec-v6/references/full-skill.md`. Each marker resolves to one entry in `skills/aztec-v6/references/bibliography.md`. These tools add entries, keep every link pinned, and check the citations.

Each entry is one Markdown list item, `- N37  [<path or URL tail>](<full pinned URL>): <one short sentence>`, sorted by path within its group; look one up with `grep '^- N37 ' bibliography.md`. For `[N37:674-687]`, append `#L674-L687` to the GitHub URL.

Groups: D docs pages, A Aztec.nr API reference, N aztec-node, P aztec-packages v6.0.0, R Noir docs, E ecosystem repos (one subheading per repo), F forum and AZIPs, W other web pages.

## Adding an entry: use add_entry.py, never a hand edit

`add_entry.py` gives the key the group's next number in `registry.json`, writes the sentence to `sentences.json`, and re-renders bibliography.md through `pins.py`, so the line lands in path order with its pinned link. A line added by hand has no registry number, so `check_citations.py` and `check_pins.py` fail and `repin.py` refuses.

```
# Dry run: prints the entry line, its number and where it goes; nothing written
python3 tools/bibliography/add_entry.py https://github.com/aztec-labs-eng/aztec-node/blob/v6.1.0/<path> "What it holds; open for ..."

# A registry key instead of a URL needs --group; --write applies
python3 tools/bibliography/add_entry.py --group E <org>/<repo>:<path> "What it holds; open for ..." --write
```

- Sources it understands: GitHub file links for aztec-packages (P, or D for the pinned docs tree), aztec-node (N, or `v6.0.0:<path>` keys at tag v6.0.0), Noir docs (R) and any other repo (E); docs.aztec.network/developers routes (D); forum.aztec.network (F); any other URL (W).
- The entry is pinned where `pins.py` says, whatever ref the URL names; a different ref is reported, so check that the cited text is at the pin.
- It refuses when the source cannot be pinned or does not exist at the pin. A new E repo needs its line in `pins.E_PINS` first, and a new F or W page its archive.org lookup in `pins.WEB_SNAPSHOTS`.
- It refuses while bibliography.md differs from what `pins.py` renders, so its only change is the new line.
- The sentence is used as written: what the source holds and when to open it. It carries no confidence notes or judgements of a project.
- Notes under an E repo heading (the repo's standing, such as third-party, archived or a proposal, and where its maintained copy lives) are in `pins.E_REPO_NOTES`: standing only, the same words for every repo of the same standing.
- Then cite the printed marker and run `check_citations.py` and `check_pins.py`.

## Pins: every link is immutable

Every entry points at something that cannot change: a GitHub file at a tag or commit, never a live website or a branch. Each group header (and, in E, each repo heading) gives the pinned base URL; the entry's tail is the path to append. Live URLs are kept only as a convenience.

| group | pinned to | live convenience link |
|---|---|---|
| D docs pages | AztecProtocol/aztec-packages commit c03bf6c776 (nightly tag v7.0.0-nightly.20261106), `docs/developer_versioned_docs/version-v6.0.0/`: the tree docs.aztec.network/developers/ is built from, and the commit at which every docs page was read for the skill, so its docs findings and cited line ranges refer to it | docs.aztec.network/developers/<route> |
| A Aztec.nr API reference | the generated HTML committed at the same aztec-packages commit, `docs/static/aztec-nr-api/mainnet/`; its text is aztec-nr's doc comments at aztec-node tag v6.0.0 | docs.aztec.network/aztec-nr-api/v6.0.0/ |
| N aztec-node | tag v6.1.0 (0a4fe66a0b); some entries at tag v6.0.0; open pull requests as compare/<base>...<head> | the issue tracker entry stays live |
| P aztec-packages | tag v6.0.0 (0219f11d81) | |
| R Noir docs | noir-lang/noir tag v1.0.0-rc.3, `docs/versioned_docs/version-v1.0.0-rc.3/` (aztec-packages v6.0.0 pins its Noir submodule at that commit) | noir-lang.org/docs/, which shows the latest Noir release |
| E ecosystem repos | one tag or commit per repo, with where it came from | |
| F, W forum and web | no git source: the full live URL plus an archive.org snapshot URL where one exists; a gist is pinned to its revision | |

All pins, the evidence for each, and the archive.org lookups live in `pins.py`. When a pin moves (say the v6 docs move to a newer commit), change it there, run `repin.py` (dry run first), and check that every cited range still points at the same text; record any moved range in `REMAP` in repin.py.

## Files

- `check_citations.py`: the offline check, run in CI by `tools/check-all.sh`. Every marker names an entry and its line range is well formed; every entry parses, is cited, has a number in `registry.json` and links to a tag or commit (or says why it cannot); every § reference names a heading. No clones, no network.
- `check_pins.py`: the online check. bibliography.md is exactly what `pins.py` renders; every pinned file exists at its commit; every tag still points at its recorded commit; every cited line range fits in its file. It reads a local clone when one has the commit, else uses the gh CLI; with `--fetch` it needs neither and reads each pinned file from raw.githubusercontent.com (CI runs it this way weekly, and on pull requests that change citations).
- `pins.py`: the pins, the E repo notes, the shared renderer (`render_bibliography`), the loader (`load_bibliography`) and the cached file lookups used by the other tools.
- `add_entry.py`: adds one entry through the registry (above).
- `repin.py`: re-renders bibliography.md with the pins in `pins.py` (and rewrites `REMAP` line ranges in full-skill.md).
- `sentences.json`: the entry sentences, keyed `<group>:<key>` (no numbers).
- `registry.json`: the append-only numbers. `add_entry.py --write` appends to it. Never edit or reuse numbers: a removed entry's number stays reserved, and a source cited again gets its old number back. Where a removed source should not be named at all, its key is replaced by `reserved:<id>` (for example `reserved:W1`), which keeps the number issued.
- `tests/`: unit tests of `check_citations.py`.

## Commands

Run all commands from the repository root.

```
# Offline citation check (what CI runs)
python3 tools/bibliography/check_citations.py

# Online pin check with no clones; GITHUB_TOKEN raises GitHub's rate limits
python3 tools/bibliography/check_pins.py --fetch
# Only what changed since the merge base with a ref (what CI runs on a pull request)
python3 tools/bibliography/check_pins.py --fetch --changed-since origin/main
# Using local clones (looked for under $AZTEC_SKILL_CLONES, by default the folder holding this repository)
python3 tools/bibliography/check_pins.py
# Also check live and archive.org URLs
python3 tools/bibliography/check_pins.py --web

# Re-pin (dry run): writes the would-be full-skill.md, bibliography.md and repin-diff.txt to a new temp dir (or --out DIR)
python3 tools/bibliography/repin.py [--out DIR]
# Re-pin for real: backs up what changes, then rewrites bibliography.md (and REMAP line ranges in full-skill.md)
python3 tools/bibliography/repin.py --write
```

`repin.py --write` copies each file it will change to `backups/{full-skill,bibliography}-<YYYY-MM-DD-HHMM>-before-repin.md`, checks each copy's sha1, prints the paths, and refuses if a backup already exists. It refuses to run if bibliography.md holds a line it does not own (a hand edit) or an entry it cannot pin. It is idempotent: a second run changes nothing.

`check_pins.py` caches its answers per commit in `~/.cache/aztec-skills-bibliography/` (or `$BIBLIOGRAPHY_CACHE_DIR`), since a commit's content never changes, so a warm run makes only the tag checks. It warns about entries that cannot be pinned (the live issue tracker, a repository that was unreachable) and web pages with no snapshot.
