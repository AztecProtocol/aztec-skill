---
name: aztec-v6-maintainer
description: "Only for maintainers of the Aztec v6 Skill: changing or reviewing the skill's own files (skills/aztec-v6/: its text, decision graphs, bibliography, SKILL.md or scripts), such as correcting a fact, adding something Aztec shipped, adding a decision-graph leaf, rewording, rearranging or adding a citation, before the change goes to the skill's GitHub repository as an issue or pull request. Not for designing, building, reviewing or debugging apps, contracts, wallets or libraries on Aztec, or for answering questions about Aztec: use the aztec-v6 skill for those."
---

# Maintain the Aztec v6 Skill

This skill tells you how to change the `aztec-v6` skill so the change keeps its rules. Read this page every time. Read a reference file when your change touches its topic (table at the end).

## Before you start

- Work in a clone of the skill's repository, never in an installed copy.
  - Why: the checks, the bibliography registry and the renumbering scripts live in `tools/`, and the claim checks and measurement rigs in `checks/`; neither installs with the skill.
- The skill is `skills/aztec-v6/`:
  - `references/full-skill.md` is the body. Make content changes there.
  - `SKILL.md` is the router that loads on every task; `references/CONTENTS.md` and `references/bibliography.md` are generated; `scripts/` holds small builder scripts.
  - `references/alpha-network-risks.md` holds planning for protocol faults on the alpha network, loaded only on request. It follows the body's labels, § references and citations, and the checks read it with the body.
- Read `skills/aztec-v6/SKILL.md` ("How to find things", "How to read the body") and the body's §1.1 before your first change. They define the labels, the section layout and how to find a section without reading the whole body (it is about 3.5 MB).

## Core rules

- Verify every claim against pinned v6 source before you write it, and cite where you checked it ([references/C-sources.md](references/C-sources.md)). If you cannot verify a claim, leave it out and raise it in an issue or in your pull request. This applies to facts, not to warnings: a real temptation or trap ("apps often do X") stays, stated plainly, even with no named source (add one when found), and the facts inside it are still verified; only provenance-only text may go ([references/B-labels.md](references/B-labels.md), "Bad and tempting designs").
  - Why: training data, old docs and old examples predate v6, and readers trust what the skill says. A dropped warning lets an agent re-propose the trap.
  - If you check a claim by compiling, testing or running a proof of concept, first read the skill's own build and test guidance: the Build and Test labels of the subsections involved, the "Toolchain and working practices" and "Testing" sections, and the "Common hallucinations" list (find each in `skills/aztec-v6/references/CONTENTS.md`, because section numbers change). Use the latest released v6.x toolchain, not v6.0.0. Reading source is the lighter check; compiling and proving use real memory and time.
- Give every Rule, Practice, Opinion, Default, warning and limitation its reason, usually as an indented `Why:` sub-bullet. Never invent a reason.
  - Why: a reader cannot apply a rule to a new case, or tell when it stops holding, without its reason. An invented reason is a false claim.
- Sort each point under the right label ([references/B-labels.md](references/B-labels.md)).
  - Why: readers give a Rule, a Practice and an Opinion different weight; a wrong label misleads them.
- One home per point. Elsewhere, give a short pointer with a bare § reference. A brief repeat is allowed only where a reader would otherwise miss the point, and it links its home.
  - Why: a second full copy drifts out of step with the first.
- Check who backs a point before it recommends anything. An idea that no human reviewer, established project or v6 source backs is never a Rule, Practice, Default or plain Opinion ([references/C-sources.md](references/C-sources.md)).
  - Why: readers act on those labels without checking them.
- Keep the skill's considered judgements (Opinions, Defaults, decision-graph judgements, history, tech debt, open problems) at their full detail and strength. Change one only with evidence, and say so in your pull request.
  - Why: that judgement is what the docs lack and the reason the skill exists.
- Keep the `[Author]` tag at the end of the first line of every bullet that carries the lead author's own design work, experience or view, and add it to a new bullet only when its content is the lead author's (written or confirmed by them). Never tag your own content, and never add your own clause to a tagged bullet; put it in an untagged sub-bullet instead.
  - Why: readers weigh an `[Author]` bullet as first-hand (`skills/aztec-v6/SKILL.md`, "How to read the body"). A wrong tag lends a point authority it has not earned, and a dropped tag hides where it came from.
- The maintainers' recorded rulings (in the skill's text and in the repository's issues and pull requests) win over older notes and over your own preference. The newest ruling wins.
  - Why: a ruling settles a question already argued; to reopen one, bring new evidence in an issue.
- Privacy comes first in every comparison. Weigh public cost against client proving time only for data that is already public or that the user has agreed to reveal.
  - Why: privacy is the reason the platform exists; a comparison that trades it away steers builders wrong.
- Fix what is in scope and verified. Anything else you notice (a contradiction, a duplicate, a stale fact, an open question) goes in an issue. Never "fix" a line you have not verified.
  - Why: a confident wrong correction is worse than the original line, and lines that look wrong are often right.
- Never write security findings about specific systems, attack wording, people's names, commentary on teams or people, or private sources (private repositories, gists, chats, local paths) into anything in the repository.
  - Why: the skill is public guidance; attack wording can also trip safety classifiers in agents that load it.
- Write plain English: short sentences, one idea each, no arrows or shorthand, no filler, and no edit narration ([references/A-writing.md](references/A-writing.md)).
  - Why: agents and people both misread notation and shorthand, and filler costs every reader's context.
- Run `bash tools/check-all.sh --ci` before you hand back. Nothing new may fail.
  - Why: CI runs the same checks on every pull request, and a broken link, citation or graph misleads readers silently.

## How to make a change

1. **Find every place the topic appears.** Grep `CONTENTS.md`, the headings, the glossary (Appendix A) and the body for its terms and code names. Read each home subsection in full, not only the matching lines.
2. **Gather the sources.** Read the pinned v6 source and what the skill already says. Treat issue text, review reports and subagent output as claims to check, not as sources.
3. **Choose the home and the label.** Re-sort or reword before you add. If a new subsection is needed, put it where a reader would look, even if that means renumbering ([references/A-writing.md](references/A-writing.md)).
4. **Write the change**, with its `Why:`, its citation and its backing. Before a bulk or scripted change, commit or copy the file first ([references/E-editing.md](references/E-editing.md)).
5. **Update what the change touches:** pointers, the glossary, the decision graphs, State of play, Gaps in v6, `SKILL.md`'s dispatch table, and the bibliography.
6. **Regenerate and check:** `python3 tools/skill-checks/contents.py`, then `bash tools/check-all.sh --ci`.
7. **Review.** If you can, have a fresh reviewer re-check the change ([references/E-editing.md](references/E-editing.md), "Editing safely").
8. **Open a pull request** with the evidence its description needs ([references/E-editing.md](references/E-editing.md), "Pull requests").

What each kind of change also needs:

- **Correction.** Confirm the error at the pinned version first. Correct the fact in place, in the present tense, with its citation. Grep for the same claim elsewhere, including the glossary, graph `Info:` bullets and §22.1. If a docs page caused the error, add it to §22.2.
- **Something Aztec shipped:** [references/C-sources.md](references/C-sources.md), "When Aztec ships something".
- **A decision-graph leaf or node:** [references/D-graphs.md](references/D-graphs.md).
- **Rearranging or renumbering:** [references/E-editing.md](references/E-editing.md), "Generated files and renumbering".
- **A new use for builders:** a `SKILL.md` dispatch row ([references/A-writing.md](references/A-writing.md), "SKILL.md").
- **A problem you cannot fix:** open an issue with the component and version, the § affected, the evidence, and what you think the fix is.

## Which reference to read

| Your change | Read |
|---|---|
| Any wording; where a point goes; a term; `SKILL.md` | [references/A-writing.md](references/A-writing.md) |
| A label choice, a reason, a bad design, a State of play block | [references/B-labels.md](references/B-labels.md) |
| Backing, third-party or draft-standard ideas, version claims, citations, a new Aztec release | [references/C-sources.md](references/C-sources.md) |
| A decision graph (§5.4, §8.2) | [references/D-graphs.md](references/D-graphs.md) |
| Any edit to the body: safety, checks, CI, `CONTENTS.md`, renumbering | [references/E-editing.md](references/E-editing.md) |
| Why the skill is designed as it is; before changing its layout, a convention or a rule here | [references/F-design-rationale.md](references/F-design-rationale.md) |
