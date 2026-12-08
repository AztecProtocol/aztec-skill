# F. Design rationale

Why the `aztec-v6` skill is shaped as it is. Read this before you change its layout, a convention or a rule in this maintainer skill, so you do not undo a deliberate choice. Each entry gives the choice, why, the evidence (by kind), the alternatives considered, and what would justify revisiting it. To reopen a choice, bring that evidence in an issue (SKILL.md, "Core rules": the newest recorded ruling wins).

Contents:
1. One body file, not split
2. SKILL.md as a dispatch table; the body read by grep and line ranges
3. The label scheme and its order; every Rule has a Why
4. Decision graphs as the core of choice-making
5. One home per point, plus pointers
6. State of play blocks
7. Unvetted designs only as areas to explore
8. Naming ecosystem projects
9. Pinned sources and the bibliography
10. No security-finding wording
11. Unmerged AZIPs are not standards
12. Tests measure findability and tokens
13. A separate maintainer skill
14. No "keep growth small" rule

## 1. One body file, not split

- **Choice:** the whole body is one file, `references/full-skill.md`, with generated `CONTENTS.md` and `bibliography.md` beside it. One reference file sits apart from the body: `references/alpha-network-risks.md`, planning for protocol faults on the alpha network, loaded only on request (maintainers' ruling, 2026-12-04), so that fault planning does not worry agents building a proof of concept. It is about one topic, not a split by section, and the checks read it with the body.
- **Why:**
  - An agent pays for the lines it reads, never for a file's size. Agents already read in small, targeted pieces (§2 below).
  - A split by section gives files of about 6,500 to 176,500 tokens: still too big to read whole, so agents would still grep and read line ranges. Files that look readable also invite an agent to read a large one whole.
  - In one file, one grep reaches every section. That is how cross-cutting Rules and State of play reach an agent. After a split, an agent that greps only "its" file misses them, and nothing warns it.
  - Over 2,000 § references cross sections, at least 20 tools read the body by path, and a move between files looks like a deletion in review.
- **Evidence:** a split analysis with exploratory clean-agent runs and token counts (2026-12-03); maintainers' ruling (2026-12-04).
- **Alternatives considered:** a split by section into topic-named files with a manifest, a reassembly check and cross-file link checks (designed, not adopted); a split by subsection (about 260 files; most § references would cross files); the two decision graphs as their own files (they are nearly self-contained, but agents read node ranges either way); a script that prints grep hits per subsection, giving topic-named output without a split.
- **Revisit when:** an install, upload or review target is found to limit the size of one file; findability tests (§12) show problems a split would fix; or a measured one-section pilot shows a clear token saving with no fall in scores. Moving the on-request review passes (§23.8, §23.9) into their own file is the one partial split still open; the alpha-network risk file (Choice) is the one made.
- **If it is split:** keep § numbers, `#graphnode-` anchors and bibliography keys stable (A-writing.md, "Files and scripts"). `tools/skill-checks/moved_not_lost.py` lists every removed sentence that does not reappear, so a move cannot hide a loss in either layout.

## 2. SKILL.md as a dispatch table; the body read by grep and line ranges

- **Choice:** `SKILL.md` stays about 100 lines: layout, how to find things, how to read the body, rules for every task, and a "Start a task" table that lists bare § references in reading order. Agents get line ranges from `CONTENTS.md` and read only those lines.
- **Why:**
  - `SKILL.md` loads on every task, so every line costs every builder. The body is about a million tokens and cannot be read whole.
  - Bare § references with a contents file are cheaper than titled references (titles added about 93 KB to the body when measured) and survive retitling.
  - The glossary is grepped, not linked, because links cost tokens on every read.
- **Evidence:** exploratory clean-agent runs (2026-12-03): agents followed `SKILL.md`, grepped the body, took a range from `CONTENTS.md` and read it, spending 71 to 17,010 reference tokens per question, and none read a section whole; Anthropic's skill-authoring guidance (progressive disclosure, references one level deep, a short `SKILL.md`); maintainers' rulings (2026-11-24, 2026-11-25, 2026-12-03).
- **Alternatives considered:** titled cross-references; first-use links to the glossary (retired: token cost, and grep works without markup); a row for every niche topic (rejected: a failed or slow find is fixed by a link where the agent turned away, not a new row, unless the topic is a common entry point); dispatch tables per core use (building, improving, reviewing, planning, answering), still under consideration.
- **Revisit when:** recorded agent paths show many readers failing at the same entry point, or tests favour a per-use layout.

## 3. The label scheme and its order; every Rule has a Why

- **Choice:** bullets sit under fixed labels in a fixed order (§1.1): Understand, State of play, Rules, Practices, Opinions, Watch out, Ask, How to decide, Options, Leaks, Example, Gaps in v6, Build, Test, See. Every Rule, Practice, Opinion, Default, warning and limitation states its reason.
- **Why the labels:**
  - Readers give a Rule, a Practice and an Opinion different weight. A Rule must be trustable as never optional, so only lines whose neglect breaks something are Rules. Practices ("do this by default; break it with a reason") cost time, gas or rework when broken. Opinions are judgements others may dispute.
  - Rules come straight after Understand because they rule options out before Options are weighed, and they give a review a fixed place to check.
  - Leaks follows Options because it says what each choice costs in privacy, the trade-off that matters most.
  - Watch out also lists every tempting pattern in one line, so it is the one place to scan for gotchas.
  - Rules say what to do instead, because a bare prohibition names the thing to avoid and can prompt it.
- **Why every Rule has a Why:** a reader cannot apply a rule to a new case, or tell when it stops holding, without its reason; readers ignore a skill that does not explain why. Reasons are never guessed: an invented reason is a false claim. Defaults state their reason too.
- **Evidence:** maintainers' rulings (2026-11-13, 2026-11-15, 2026-12-01, 2026-12-02), after two independent reviews of the scheme and a two-subsection pilot.
- **Alternatives considered:** one "Guidance" label (a review found hundreds of Guidance bullets mixing facts, specs, procedures and comparisons, with no clear home); Practices before Rules (an earlier order); "Trade-offs" (renamed Options); a "suggestion" tag on AI-written lines (rejected: it could read as strong); bracketed reason tags (rejected for a full-sentence Why); Rules split under lead-in lines (rejected).
- **Revisit when:** a label keeps collecting points that fit none of the definitions, the failure that ended the single Guidance label.

## 4. Decision graphs as the core of choice-making

- **Choice:** two graphs carry the main design choices: §5.4, run once per piece of state, and §8.2, run once per message, both inside the design cycle (§1.5). Each leaf names the design, its complexity and its build subsection, with Support and Trodden tags; a question whose every leaf is unbuilt or untried is marked Underexplored, and "Leaves at a glance" lists every leaf's tags. Both graphs follow one set of layout rules and one format, specified in D-graphs.md. The body keeps only what a builder needs to walk them ("How to use it"); the rules for building and changing them live in D-graphs.md.
- **Why:**
  - The right state variable or delivery route depends on several interacting answers. A graph asks them in order and lands on one design, and the tags show at once what is not built or not tried, so a builder can tell the user the cost of an answer before the user commits to it.
  - The graphs carry the maintainers' considered judgement at its strength, and many of their answers exist nowhere else.
  - An item that could change the pick is a question before the leaf; a build detail is a link at the leaf; a universal item is one link at the start. A graph never ends in a checklist, because a reader must not reach a leaf and then be told to change their mind.
  - Implementation topics are links, not repeated prose, so each is explained once and cannot drift between leaves.
  - Paths that need the same questions share one subtree through go-tos, even at the cost of cycles, because a copied subtree drifts. Each merge is provisional and carries a one-line reason, so an editor can see when one path needs a distinction and split it again. Because of these merges and cycles the structure is a graph, not a tree, and is named so.
  - The GraphNode format (one heading and anchor per node, one labelled Question, branches labelled `Answer` or `Case`, everything else `Info:`, and `GoTo` links) lets an agent tell questions, answers and information apart, read every Info bullet as it goes, jump straight to a node by line range or anchor, and lets a checker verify the structure.
  - Case order must not read as a preference the sources do not hold, and a first-match question states the reason for its order. An unsettled point is stated as open, never as an answer.
  - Builders walking a graph never need the rules for extending it, and every line in the body costs every reader, so those rules live in the maintainer skill, and the body keeps a one-line pointer.
- **Evidence:** maintainers' rulings: 2026-11-05 (the question, link and universal rule; no checklist; links, not prose; shared subtrees by go-to, split again when paths differ; judgement kept at its strength), 2026-11-06 (renamed from "decision tree" to "decision graph"), 2026-11-25 (the GraphNode format, piloted on §8.2 and then applied to §5.4; real question lines; no separate route index), 2026-11-30 (shorthand rewritten in plain English, replacing an earlier rule to keep the source wording verbatim), 2026-12-02 (case order is not a preference), 2026-12-04 (the review pages are not built for publication in CI or published from the public repository, for now), 2026-12-05 (the building rules moved out of the body). These followed an earlier graph version that ended its leaves with a checklist that reversed choices and dropped the author's wording. Exploratory clean-agent runs (2026-12-03), where both models reached the right leaf by the right path on the one graph question tried.
- **Alternatives considered:** leaves followed by a checklist (rejected); build prose repeated in each leaf (rejected: drift and length); duplicated subtrees in place of go-tos (rejected: drift); stub question lines (rejected: a question must name its options so it can be answered without reading ahead); an older format of nested bold-name bullets with "go to **Name**" in text (replaced: no anchors, and questions, answers and information were hard to tell apart); a separate route index (rejected: no value seen, and it would drift); the building rules kept in the body's "How to use it" (moved: builders do not need them); graphs in their own files (§1).
- **Revisit when:** tests show agents reaching the wrong leaf, or a point that changes the pick only appearing after the leaf (fix it with a new question before the leaf, not a checklist); or agents fail to follow the format (fix "How to use it" or the format, and update `SKILL.md`'s description of it).

## 5. One home per point, plus pointers

- **Choice:** each point lives once, in the subsection where a reader making that choice would look. Elsewhere it gets a bare § pointer. A brief repeat is allowed only where a reader would otherwise miss the point, and it links the home. A limitation every design shares is stated once in its home, never as a weakness of each design. Hub subsections route and compare, and never re-explain a mechanism.
- **Why:** a second full copy drifts out of step with the first. A weakness repeated under every option adds noise and pushes readers away from good designs.
- **Evidence:** maintainers' rulings (2026-12-01 on short deliberate repeats; 2026-12-02 on stating what a remote node learns from a PXE's queries only in §4.9); the graph-building rule in §5.4.
- **Alternatives considered:** strict no repeats (relaxed so a short linked repeat can stop a point being missed); copying a point to every place it applies (drift); glossary links on first use (retired, §2).
- **Revisit when:** recorded agent paths show a point missed because readers do not follow its pointer. Add a link or a short linked repeat on that path, not a second home.

## 6. State of play blocks

- **Choice:** a topic shaped by history, or known to need change, has one State of play block in its home subsection, straight after Understand, in up to five parts: History, Tech debt today, What better looks like, Hard problems, Research and plans. Other subsections point to it. Each research direction gets a sentence or two (what it is, roughly how it works, what success would enable); full designs go in issues.
- **Why:**
  - An AI that sees only today's rules takes temporary limits for design ideals and cannot tell which designs are expected to change.
  - When history and judgement on one topic were spread over several subsections, they read as a symmetric trade-off, and the maintainers' view could not be recovered without retyping it.
  - Research needs enough flavour that readers see the problem is understood, but the skill must not carry unreviewed designs.
- **Evidence:** maintainers' rulings (2026-12-02), after a pilot block on authorisation witnesses was approved as the pattern for every topic; the case above, where the maintainers had to restate their view on one topic because it was spread over four subsections.
- **Alternatives considered:** history scattered across subsections (the failure above); full research designs in the block (rejected: unreviewed designs); a bare "research is under way" (rejected: too thin to show the problem is understood).
- **Note:** narration of the skill's own edits stays out, but protocol and ecosystem history, tech debt and open problems are content (A-writing.md, "Writing").

## 7. Unvetted designs only as areas to explore

- **Choice:** an idea backed by no human reviewer, established project or v6 source never becomes a Rule, Practice, Default or plain Opinion. It appears only as an Option or area to explore marked "not reviewed by anyone yet; may be weak", as a caveated "Tentative opinion:", as a future-project line, or not at all. An AI-only recipe gets a line or two, with its detail in an issue, unless it is the only known way to follow a Rule.
- **Why:** readers act on Rules and Defaults without checking them. A design no human has reviewed can carry bad trade-offs nobody caught, and a confident label gives it authority it has not earned.
- **Evidence:** maintainers' rulings (2026-12-01, 2026-12-02) after a Default was found to be an AI reviewer's own design (B-labels.md, "Worked examples", the §5.16 row).
- **Alternatives considered:** a "suggestion" tag on such lines (rejected: it could read as strong); dropping every unvetted idea (not chosen: areas to explore and future projects are useful); full AI-only recipes in Build (rejected, with the one exception above).
- **Revisit when:** a human reviews the idea or a project ships it. The idea then gains the label its backing supports, and the caveat goes.

## 8. Naming ecosystem projects

- **Choice:** the maintainers decide which ecosystem projects may be named and which count as backing. A project that may be named but is unproven is cited with its design patterns treated sceptically, never as the sole basis of a Rule or Default; an idea from a project that is not named is kept unnamed, with caution that fits its backing. A new name waits for the maintainers' decision (C-sources.md).
- **Why:** naming a project lends it authority, and unproven projects carry patterns that may depart from the skill. Removing a name never removes the idea, so nothing useful is lost.
- **Evidence:** maintainers' rulings (2026-12-01, with a second round 2026-12-03).
- **Alternatives considered:** citing every ecosystem repository that offers an approach (earlier drafts did, and the maintainers later narrowed the names).
- **Revisit when:** a project matures, is archived or ships a reviewed design. The maintainers decide again; a maintained copy replaces an archived original as the source of truth.

## 9. Pinned sources and the bibliography

- **Choice:** every claim is checked against pinned v6 source. External citations are keys into a generated bibliography (`[N37:674-687]`), grouped by source with the pin in the group header, append-only and never reused. Each entry has a sentence saying what the source holds and when to open it, and any warning about a weak source. The text states the fact; the citation shows where it was checked.
- **Why:**
  - Training data, old docs and old examples predate v6, and v6 source wins where they disagree.
  - A pin shows exactly what was checked; live pages change.
  - Keys survive file moves and splits, and a pin changes in one place.
  - A warning in the entry reaches every citation of that source.
  - Stating the fact in the text keeps the skill's meaning if every link dies, and spares the reader opening sources.
- **Evidence:** maintainers' rulings (2026-11-24, 2026-11-25) on the citation form and the separate bibliography file; the pin checks in `tools/bibliography/`.
- **Alternatives considered:** alias prefixes per source in the text (replaced by keys); titled references (§2); the bibliography as an appendix of the body (moved to its own file); bare "See [key]" pointers in place of facts (rejected).
- **Revisit when:** Aztec ships a new release line. Re-pin with the tools and re-check each cited range (C-sources.md, "When Aztec ships something").

## 10. No security-finding wording

- **Choice:** no security findings about specific systems and no attack wording, anywhere in the repository. Defensive guidance stays, framed as how to build it right: bug-avoiding patterns, invariants, and threat-model questions such as "who controls this input?". Security-review material lives only in the passes loaded on request (§23.8, §23.9). A suspected security bug is reported privately (§24.2).
- **Why:** the skill is public guidance loaded by agents. Attack wording can trip safety classifiers and get those agents downgraded, and findings about specific systems do not belong in public guidance. Keeping review material in on-request passes keeps it out of context while building.
- **Evidence:** maintainers' rulings (2026-11-05, with a clarification the same day that defensive patterns and threat models are welcome).
- **Alternatives considered:** distilling audit findings into the skill as findings (rejected); a separate on-request file for the review passes (left open, §1).
- **Revisit when:** not expected; the rule protects every agent that loads the skill.

## 11. Unmerged AZIPs are not standards

- **Choice:** only AZIPs merged into AztecProtocol/governance are canonical, each read with its status field. An unmerged AZIP pull request is at most "an unmerged draft proposes …". aztec-standards and its AIP-x and ARC-x documents are one team's code and proposals ("aztec-standards' token", never "the standard"), and today's token interface is a draft open to change.
- **Why:** official-sounding names, and draft pull requests in the official repository, lead agents to treat interfaces as settled and widely endorsed, and to carry over whatever weaknesses they have. A draft carries no endorsement and has not been reviewed or accepted; over-weighting it crowds out better reasoning. Even a merged AZIP governs the specification, not the implementation, so it is read against v6 source.
- **Evidence:** maintainers' rulings (2026-11-30, 2026-12-02); the governance repository's AZIP process and its Standard category (§1.1).
- **Alternatives considered:** citing aztec-standards' contracts as "the token standard" and draft AZIPs as requirements (earlier wording, replaced).
- **Revisit when:** a proposal merges into the governance repository, or the repository sets up a separate standards track. Cite it then as a standard, with its status.

## 12. Tests measure findability and tokens

- **Choice:** the release bar is that an agent with only the installed skill gives the answers the maintainers would, including history, tech debt, open problems and research directions. Tests check it: fresh agents enter through `SKILL.md` with no section hints, two blind graders score their answers point by point against a versioned answer key, and each run records the path taken, separates points lost on the route from points the skill lacks, and, for clean agents, counts the tokens spent. Still open: keys that locate each answer in the skill, with an independent source beside it, and scores per question for whether the answer was found, the § reached, the number of reads and the tokens.
- **Why:**
  - Checking that each source line appears somewhere missed insight that was present but fragmented (§6).
  - The skill is the canonical home of many answers, such as the decision graphs, so the question is whether they can be found, and found efficiently.
  - The recorded path shows where an agent turned away, which is where a link fixes the miss (§2).
  - Where a key and the skill disagree, the disagreement is a skill fix, not a key point.
- **Evidence:** maintainers' rulings (2026-12-02, 2026-12-03); a pilot topic run before and after its State of play block.
- **Alternatives considered:** line-coverage checks (not a measure of reproduced insight); keys built with the skill excluded (suited to a correctness audit, not findability); a new `SKILL.md` row for each miss (rejected, §2).
- **Revisit when:** the scoring changes, which happens only through a new key or rubric version, never by editing one a run has used, so runs stay comparable.

## 13. A separate maintainer skill

- **Choice:** the rules for changing the skill are their own skill, `skills/aztec-v6-maintainer/`, general and public. It loads automatically in a clone and can be installed alone. Contributions go through GitHub issues and pull requests. `skills/aztec-v6/SKILL.md` carries one line pointing to it; `CONTRIBUTING.md` is a short page for humans, and a short root `AGENTS.md` points agents here.
- **Why:** builders never install maintainer text; its own description can trigger on edit requests that name no Aztec topic; it can grow without touching the builder package. It assumes nothing about the maintainer's machine or task tracker, because outside contributors share none of it.
- **Evidence:** maintainers' ruling (2026-12-03), choosing between three options.
- **Alternatives considered:** a reference file inside `skills/aztec-v6/`, loaded only for edit requests (one install, but every builder carries maintainer text); `CONTRIBUTING.md` as the only home (conventional on GitHub, but it does not ship and agents do not load it by default).
- **Revisit when:** agents asked to change the skill load the builder skill and miss this one, the risk the chosen option carries.

## 14. No "keep growth small" rule

- **Choice:** there is no size budget. Say what is needed in full, in bullets; cut repeats, filler and verbosity; re-sort before you add (A-writing.md, "Writing").
- **Why:** a line squeezed to meet a growth limit becomes meaningless or unintelligible. Bullets are the guard against verbosity. Size costs nothing until lines are read (§1).
- **Evidence:** maintainers' ruling (2026-12-03), replacing an earlier instruction to keep a pilot's growth small.
- **Alternatives considered:** a growth limit per pass (dropped); a trim pass by size (narrowed to repeats and verbosity only).
- **Revisit when:** a hard size limit at an install target bites. Meet it by changing the layout (§1), not by cutting needed content.
