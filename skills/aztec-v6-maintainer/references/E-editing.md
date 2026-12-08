# E. Editing safely, checks and pull requests

Contents: Editing safely; Generated files and renumbering; Checks and CI; Pull requests.

## Editing safely

- Before a bulk or scripted change to `full-skill.md` or `SKILL.md`, commit first.
  - Why: a large uncommitted edit that goes wrong cannot be recovered.
- Build on any uncommitted edits you find (`git status`), never over them.
- One writer per file at a time. Reviewers and researchers may run in parallel, read-only.
  - Why: parallel writers overwrite each other.
- Do mechanical changes by script, guarded by the checks. Do wording by hand, reading the sources.
  - Why: a script does not skip rows, and bulk regex rewording loses meaning.
- A reviewer who did not write the change re-checks every changed line against its sources (opening them itself), plus the label, backing, `Why:`, duplicates (grep), plain English, and that removed lines lost nothing (`moved_not_lost.py`, below, then read what it flags). Give a reviewer the files and the question, not your conclusion. One review per change: no repeated passes over unchanged text.

## Generated files and renumbering

- `references/CONTENTS.md` is generated: after any change to a heading, a graph node or line ranges, run `python3 tools/skill-checks/contents.py`.
- `references/bibliography.md` is generated from `tools/bibliography/` (`C-sources.md`).
- Renumber by script, from the highest number down. Update every bare § reference in the body (decision graphs and glossary included) and `SKILL.md`; keep citation keys and `#graphnode-` anchors as they are. The § references in `bibliography.md` sit in its entries' text (their sentences and "(has v6 errors: see §22.2)" flags) and in the E repo notes that `tools/bibliography/pins.py` renders from `E_REPO_NOTES`. Change them by script, never by hand: entry text in `bibliography.md`, plus the same sentence in `tools/bibliography/sentences.json` where it holds the reference, and repo notes in `pins.py`. Then run `repin.py` (`tools/bibliography/README.md`), which re-renders the file from its entries and `pins.py` and refuses any line it does not own, and `check_citations.py`, which checks that every § reference names a heading. Then regenerate `CONTENTS.md`. To make room for a new subsection, `tools/renumber/shift_subsections.py SECTION FIRST` moves that section's subsections from FIRST up by one, in headings and in § references (`--help`; run it with `--dry-run` first, and name `skills/aztec-v6/SKILL.md` and `skills/aztec-v6/references/alpha-network-risks.md` as well as the body). It moves only references written with a § sign, so grep first for ranges whose second number lacks one and for deeper numbers such as §17.1.2. To move subsections or whole sections, reorder sections or split one, `tools/renumber/move_sections.py PLAN.json` builds one old-to-new map from a plan of the new layout and rewrites every reference once, ranges and the files you list included (`--help`; run it with `--dry-run` first; `tools/renumber/plans/example-move-plan.json` is a worked plan). For any other renumbering, write the script for the job and attach it to the pull request. Run every check afterwards.
  - Why: a missed reference silently points at the wrong section.

## Checks and CI

- `bash tools/check-all.sh --ci` runs what CI runs; `bash tools/check-all.sh --help` lists the checks, groups and flags. Each check's rules live in the tool it calls.
- Required checks must pass. Known-failing checks print their recorded reason and do not fail the run (unless `--strict`).
- A plain run without `--ci` also runs `tools/bibliography/check_pins.py`, which needs a `gh` login that can read every cited repository (or local clones at the paths in `pins.LOCAL_CLONES`) and network access for `git ls-remote`. Without them, run `--ci`; the maintainers run the pins check before merging a change that adds or moves citations.
- Rule: nothing new may fail. Paste the summary line into your pull request.
- Before you commit, run `python3 tools/skill-checks/moved_not_lost.py --worktree` (or give a range, `BASE..HEAD`; `--help` lists the options). It lists every sentence removed from `skills/aztec-v6/` or `skills/aztec-v6-maintainer/` that is neither still in the skill, perhaps reworded or moved, nor listed as a deliberate cut. Restore each one, or list it as a cut. `check-all.sh` runs it on the last commit as a warning; with `--base REF` it checks everything since the merge base with REF and must pass, which is how CI runs it on a pull request.
  - Why: a diff shows a move as a deletion plus an addition, so a fact dropped in a rewrite, merge or move is easy to miss in review.
  - List deliberate removals under a heading that starts "Deliberate cuts" in a Markdown file your change adds or modifies (such as your notes), or in a file you pass with `--cuts`. In a pull request, put them in its description: CI saves the description and passes it with `--cuts`. One bullet per cut, in one of these forms; text after the quote or identifier is the reason, for readers:
    - a quote of at least 12 characters: `- "Other partial-note permutations could make interesting future projects" (duplicate of the bullet above)`;
    - a path and the line numbers before the change: `- full-skill.md:5120-5124 (old project list, moved to an issue)`;
    - a rename: ``- rename `RevocablePrivateSet` to `OverlapPrivateSet` ``.
  - It checks loss, not meaning: a sentence whose number, "not" or condition changed can still pass as moved.
- CI (`.github/workflows/checks.yml`) runs on every pull request and every push to main, with no path filter. One job runs `check-all.sh --ci`, adding `--base` and the pull request description as `--cuts` on a pull request; another checks the plugin packaging (`claude plugin validate --strict .`, and test installs in Codex and Gemini CLI). The tools use standard-library Python only, formatted and linted with ruff at the version the workflow pins (`ruff format .`; `ruff.toml` sets the rules); keep them that way.

## Pull requests

- Keep one topic per pull request, and commit only your own files, by explicit path.
- The description gives:
  - what changed and why, with the § numbers;
  - each source you opened, pinned to a version (a tag or commit, with line ranges);
  - what you could not verify, and any issue you opened;
  - any line your change goes against, said plainly, with where your idea comes from and the pros and cons of both;
  - each demotion or removed project name (`C-sources.md`);
  - your Deliberate cuts list, if you removed anything ("Checks and CI");
  - the `check-all.sh` summary line.
- A question for the maintainers goes in an issue, one question per issue: the background, the problem, the options with pros and cons, and your recommendation. Check first that the skill and closed issues have not already settled it.
- Never put a suspected security bug in a public issue or pull request; report it privately as the body's §24.2 says.
