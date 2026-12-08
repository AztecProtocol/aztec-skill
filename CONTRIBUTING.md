# Contributing to the Aztec v6 Skill

This repository holds the `aztec-v6` agent skill (`skills/aztec-v6/`), the plugin marketplace that installs it (`.claude-plugin/marketplace.json`), and the tools that check it (`tools/` and `checks/`). The rules for changing the skill are in the `aztec-v6-maintainer` skill (`skills/aztec-v6-maintainer/`). If you use an AI agent, it loads that skill automatically in a clone of this repository (through `.claude/skills/` or `.agents/skills/`); otherwise point it at `AGENTS.md`.

## Issues

Open an issue for a wrong or missing point in the skill, a question about it, or an idea you are not going to build yourself. Include:

- the section (§ number) or file affected;
- the Aztec component and version, and a link to the source pinned to a tag or commit;
- what is wrong or missing, and what you think the fix is.

Do not report a suspected security bug in Aztec code or a contract in a public issue. Report it privately, as §24.2 of the skill says.

## Pull requests

1. Fork the repository and make a branch.
2. Make the change following `skills/aztec-v6-maintainer/SKILL.md`. One topic per pull request.
3. Run the checks (below). Nothing new may fail.
4. In the description, give the evidence: what changed and why, each source pinned to a version, what you could not verify, and the checks' summary line.

## Checks

```
bash tools/check-all.sh --ci     # what CI runs
bash tools/check-all.sh --help   # every check, group and flag
```

The checks need Python 3 and its standard library, plus [ruff](https://docs.astral.sh/ruff/) for formatting (`pip install ruff`; CI pins the version in `.github/workflows/checks.yml`; `ruff format .` fixes formatting, and `ruff.toml` says which files and rules it covers). CI runs on every pull request and every push to main. It checks the decision-graph format, that the section map (`CONTENTS.md`) is current and its links resolve, that every § pointer lands on an existing subsection and label, that every citation has a well-formed, pinned bibliography entry and every entry is cited, that the skills' frontmatter and the plugin packaging agree, that the shipped scripts run on their examples, that the Python compiles, is formatted and passes ruff, and the tools' unit tests. A second job validates the plugin with `claude plugin validate --strict .` and installs it in Codex.

On a pull request, CI also checks that skill text the pull request removes is moved, not lost: every removed sentence must still be somewhere in the skill, or be listed as a deliberate cut. To cut something on purpose, add a section like this to the pull request description (the format is in the header of `tools/skill-checks/moved_not_lost.py`):

```
## Deliberate cuts
- "a quoted part of the removed sentence, at least 12 characters" (why it goes)
- skills/aztec-v6/references/full-skill.md:5120-5124 (the removed lines, numbered as before the change; why)
```

When a pull request adds citations or bibliography entries, CI also reads each cited file at its pinned commit and checks that the cited lines exist (`tools/bibliography/check_pins.py --fetch --changed-since`). Add entries with `tools/bibliography/add_entry.py`, never by hand (its README says how). A weekly workflow (`.github/workflows/links.yml`) checks the external links in the shipped Markdown and every pin in full; it never runs on pull requests.

## Claim checks

`checks/claims/` holds small Aztec v6 projects that ran claims in the skill on a real toolchain, and `checks/rigs/` the measurement scripts behind some of its numbers. They need the Aztec toolchain and are run by hand, not in CI: they are the migration aid for a new Aztec release (`checks/README.md` says why they exist, and how to re-pin and run them). A claim check shows that something runs, never that a design is good.

## Commit titles and releases

Pull requests are squash-merged, and the pull request title becomes the commit message, so the title must be a [Conventional Commit](https://www.conventionalcommits.org/) (a CI job checks it):

- `fix: ...` corrects the skill or a tool (a patch release);
- `feat: ...` adds guidance, a section, a script or a check (a minor release);
- `docs: ...` changes the README or contributor files only;
- `chore: ...` is maintenance that users do not see (CI, formatting, refactors).

Add `!` after the type (`feat!: ...`) for a change that breaks how people install or use the skill. Releases are made by [release-please](https://github.com/googleapis/release-please): after each merge to main it keeps a release pull request open that raises the version, updates `version` in `.claude-plugin/marketplace.json` and writes `CHANGELOG.md`. Merging that pull request tags the release `v<version>`. Never edit the version by hand. Claude Code and Codex treat a new version as an update; `gh skill` resolves the latest tagged release.

## Licence

The repository is under the Apache License 2.0 (see LICENSE and NOTICE). Unless you say otherwise, a contribution you submit is licensed under the same terms, as section 5 of the licence says.
