# C. Backing, verification and citations

Contents: Who backs a point; Unvetted and unbuilt ideas; Third-party repositories and standards; Verifying against source; Citations and the bibliography; When Aztec ships something.

## Who backs a point

Any bullet that recommends, forbids or picks something needs one of these:

- a human: the maintainers' recorded judgement, Aztec docs or Aztec team code comments, or another named human reviewer;
- an established project. The maintainers decide whether a project may be named and whether it counts as backing. Do not add a project name the skill does not already use: describe the idea unnamed and let the maintainers decide at review. A project the skill names with caution ("one approach") is never the sole basis of a Rule or Default;
- a fact shown by v6 source or a test: it does not compile, it reverts, it reveals X. A build check shows that something runs, never that a design is good.

## Unvetted and unbuilt ideas

- An idea with none of that backing (from an AI, a reviewer, or an unproven project) never becomes a Rule, Practice, Default or plain Opinion. It may appear only as an Option or area to explore marked "not reviewed by anyone yet; may be weak" (and "not built" where so), as a "Tentative opinion:" with the same caveat, as a future-project line, or not at all.
  - Why: readers act on Rules and Defaults without checking them.
- A Rule may still rest on a fact shown by source or a test.
- Demoting a point never weakens a privacy requirement. List each demotion, and each project name you remove, in your pull request.
- A recipe for an unbuilt design with human or shipped backing stays in Build under a "not built" heading. A recipe only an AI has proposed gets a line or two (an Option marked "not built" and "not reviewed by anyone yet; may be weak", or a Gaps in v6 line), and its detail goes in an issue. Exception: an AI-only recipe that is the only known way to follow a Rule stays, short and with that caveat, and is never a Default.
- Keep hedges ("probably", "may") where the source has them. Where the maintainers left a call open, the result is a suggestion a developer may beat; safety rules stay firm.

## Third-party repositories and standards

- Material from a third-party repository is "one approach, from <repo>", and its defaults are that repository's defaults. A whole build from one repository stays whole in Build; its firm points move to Rules or Practices that link back.
- When a repository is archived and a maintained copy exists, cite the maintained copy as the source of truth.
- Removing a project's name never removes its idea: keep the idea unnamed, with caution that fits its backing ("from an unreviewed third-party project; may be weak").
- Only AZIPs merged into AztecProtocol/governance are canonical (§1.1). Never cite an unmerged AZIP pull request as a standard, requirement or reason; at most "an unmerged draft proposes …". aztec-standards and its AIP-x and ARC-x documents are one team's code and proposals: write "aztec-standards' token", never "the standard".
  - Why: official-sounding names lead agents to copy interfaces as settled, carrying over whatever weaknesses they have.
- Treat today's token interface as a draft open to change: state what it lacks as a fact, present token-side designs as candidate extensions, and never list "needs a token you write" as a con.
- Tips from skills, plugins or notes written for older Aztec versions are suspect. Keep one only if it holds at the pinned v6 source, and cite the v6 evidence. A bibliography entry may carry a confidence note about its source; respect it.

## Verifying against source

- The skill targets Aztec v6. Releases on the v6 branch after v6.0.0 (v6.1.0 and later) count as v6. Before calling a feature "main only", check the v6 branch (`git log v6.0.0..origin/v6` in the repository that holds it). Label precisely: "in v6.1.0", "on the v6 branch, not in v6.1.0", or "on main, not in v6.1.0".
  - Why: a feature wrongly labelled "main only" is a feature builders skip.
- Check code at the pinned tag or commit, not a branch head. The bibliography's group headers say which tag or commit each group is pinned to.
- Check every "cannot", "must", "only" and "doesn't" before you write it.
- Facts from a snapshot of a repository you cannot update carry the snapshot date.
- Measure rather than estimate, and cite the measurement with its toolchain versions. If a cost is unmeasured, say so and name the measurement that would settle it.
- To show that a claim runs, `checks/claims/` holds small v6 projects. They are run by hand, because they need the Aztec toolchain and most need a local network or TXE; `checks/README.md` explains them and how to re-pin them to a new release.

## Citations and the bibliography

- Cross-references are bare `§8.10`. The only internal links are § references and `#graphnode-` links.
- External citations use the bibliography: `[N37]`, or `[N37:674-687]` for lines 674 to 687 of entry N37. Keys are append-only and never reused.
  - Why: stable keys survive file moves and splits.
- Every link, including a repository you mention by name, is pinned: a GitHub file at a tag or commit, never a branch. Forum and web pages keep their live URL plus an archive.org snapshot where one exists.
- Add an entry only with `tools/bibliography/add_entry.py` (dry run first, then `--write`), never by hand. `tools/bibliography/README.md` covers its rules and what to do when it refuses.
  - Why: a hand-added line has no registry number and breaks the pin checks.
- The entry sentence says in about 10 to 15 words what the source holds and when to open it. A warning about a weak or wrong source goes in its entry, so every citation inherits it.
- The text states the fact; the citation only shows where it was checked.

## When Aztec ships something

1. Place it: a v6 tag, the v6 branch, or main only. A new major version is a decision for the maintainers.
2. Find every affected line: grep the feature's names, Gaps in v6, State of play "Research and plans" and "Tech debt today", "not in v6", "planned for", "on the v6 branch", "on main", "not built", graph `Info: Support:` tags, §22.1, §22.2 and §23.2.
3. Update in place, in the present tense: move the gap to Build with the version it shipped in, update Support and Trodden tags and "Leaves at a glance", rewrite what the change resolves in State of play, and re-check Defaults and Opinions that rested on the old limit.
4. Re-pin: add new sources with `add_entry.py`. Moving an existing pin to a newer tag is `pins.py` plus `repin.py` (see the bibliography README); check that every cited line range still points at the same text. `repin.py` rewrites the body's ranges only, so check those in `references/alpha-network-risks.md` by hand. Re-pin the claim checks with `checks/repin.py`, re-run them, and re-check each skill line whose check fails or changes result (`checks/README.md`).
5. Update `SKILL.md` if a version, a script's behaviour or a dispatch row changes.
6. Open issues for what you could not update.
