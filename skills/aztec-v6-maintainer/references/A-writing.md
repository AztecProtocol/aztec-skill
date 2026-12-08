# A. What the skill is for, writing, and where things go

Contents: What the skill is for; Writing; Where things go; Files and scripts; SKILL.md.

## What the skill is for

- §1.1 says what the skill is for and what it leaves to the docs. Judge a change by whether an agent working from an app's requirements can find every relevant building block and compare them (what leaks, concurrency, revocation, built or not, backing).
  - Why: real requirements are niche combinations that no single recipe covers.
- Point to upstream references for exhaustive API detail rather than copying it, and keep the tip that qualifies a pointer beside it.
  - Why: copied manuals drift and bloat the skill, and the tips are what the docs lack.
- Check the skill against the docs' recommended `CLAUDE.md` / `AGENTS.md` block for agents (§19.3 lists it). Where the skill narrows or departs from it, say so, with the reason, as §19.3 does for §19.9's rule against retry and polling logic. Where they disagree on a fact, v6 source decides.
  - Why: the docs tell developers to put that block in the project's agent instructions file, so an agent may read both, and two sources that disagree without saying so leave it to pick one.
- An agent with only the installed skill must give the answers the maintainers would, including history, tech debt, open problems and research directions. Material that does not ship (issues, notes, other repositories) does not count as covered.
- Cover every viable approach, each with when it fits. Recommend no incorrect or weak approach. Use a lone "prefer" only when one approach really dominates.
  - Why: a single answer written by accident hides better designs.
- Write requirements for builders as checkable statements, as §1.1's last bullet says. Never cite how few products follow a privacy practice today as a reason to soften it.
  - Why: builders run their products through the skill, and current practice is often what needs fixing.
- Add a clarification only when readers have got the point wrong more than once, or when the skill itself is wrong. Word it narrowly, naming the exact key, type or mechanism, and check its edge cases. If it cannot be both precise and short, leave it out.
  - Why: a broad "does not" is false at its edges, and a misleading line costs more than a missing one.
- A new rule names the failure it prevents. When an agent fails while building on Aztec and the lesson is general, propose the skill change with the symptom, cause, evidence and fix, and where possible a check that would catch it.
- A limitation shared by every design is stated once in its home, never as a weakness of each design. Example: what a remote node learns from a PXE's queries lives only in §4.9, never as a Leak of a state variable or option. Leaks from what lands onchain still count everywhere.
  - Why: a weakness every design shares adds noise and pushes readers away from good designs.

## Writing

- No arrows, no `=` or `≠` as prose, no abbreviations such as `fn`, `w/` or `w/o`. Write "Don't", not "Do not", in Rules.
- Cut slogans, filler and generic advice, but never squeeze a line until it loses its sense. Background, design reasoning, history and opinions are content, not filler.
- Present tense for current facts. No narration of the skill's own edits ("now", "no longer", "this corrects …"). Version facts ("added in v6.1.0") and protocol or ecosystem history are content.
  - Why: edit narration makes the skill read like a changelog; design history tells a reader when a limit is temporary.
- Give every PR, issue or AZIP number with its title: AZIP-10 "New message-signing and fallback public keys".
- Where several routes exist, name the route, never "the" route (never "the non-interactive handshake").
  - Why: "the" implies there is one, and readers build the wrong one.
- Say "app", not "dApp", except in quoted text. Name organisations exactly: the Aztec Foundation and Aztec Labs are separate.
- Distil a source into one to three sentences per point; never paste it.
- Before a change that sets or changes style across many sections, propose one small sample in an issue and get a maintainer's agreement.
  - Why: a large run in the wrong style is expensive to undo.

## Where things go

- If the concept already has a home (grep the body and the glossary for it and its synonyms), improve that home. Put a point in the subsection where a reader making that choice would look. A hub subsection (such as §7.5 Payments) routes and compares, and never re-explains a mechanism.
- Copies of docs shrink to the load-bearing fact plus its citation ("A function may emit at most 16 private logs [key]"), never a bare "See [key]". Keep a copy whole when an agent needs it in place (core API shapes, limits, steps). Never remove copies in bulk.
  - Why: the skill must keep its meaning if every link dies.
- One meaning per term and one name per concept. Check the glossary before you introduce a term; often a qualifier is enough. Aliases appear only in the term's glossary entry.
  - Why: an agent takes a term's meaning from the nearest definition and applies it elsewhere.
- Glossary entries are `- **Term (code names, aliases)**: meaning. (§best; §next)`. List the best section first, then only the few others a reader would learn from, ordered by how good their information is, never every section that mentions the term. Builders' everyday words from Ethereum, web2 and other chains (`msg.value`, ERC-20, polling) get entries too: say what corresponds on Aztec, or that nothing does. A word with two senses names both and routes each. Do not link the body to the glossary.
  - Why: agents grep it, and links cost tokens on every read. A pointer to every mention hides the section that answers among ones that don't.
- What v6 lacks goes in the topic's Gaps in v6, with a workaround or "none known yet". Libraries and patterns still to build go in §21.3; missing public references in §24.1. An unbuilt idea gets a line or two ("could make an interesting future project"); its full design goes in an issue.
- Security-review material (actors and invariants, full audit) lives only in the passes loaded on request (§23.8, §23.9), written defensively.
- Planning for protocol faults on the alpha network (kinds of fault and what each could make wrong, limits, pauses, what public data to watch) lives only in `references/alpha-network-risks.md`, loaded on request, in neutral design words with no list of invariants. §14.14 keeps a short, calm summary and the pointer, and §1.1 a one-line pointer.
  - Why: the system is extremely well audited, and fault planning in the body would worry agents building a proof of concept, which should assume the protocol has no bugs (§14.14, Practices).
- Notes to maintainers, task lists, raw threads and link dumps stay out of the body: they spend a builder's context without telling them what to do.
- A numbered spec or checklist (such as §16.3's R1 to R17) stays whole in one place, each item marked "ships" or "proposal".
- Worked examples: link an existing open-source example or docs snippet. Add no shipped example code without the maintainers' agreement.

## Files and scripts

- `skills/aztec-v6/` holds only what a builder's agent needs. Build sources and generators go in `tools/<name>/`.
  - Why: everything in `skills/aztec-v6/` installs on every builder's machine.
- The skill may ship small standard-library Python scripts an agent can run at once (such as `scripts/fee_estimate.py`). Rigs that need a local network or `node_modules` stay in `checks/rigs/`. Comment a shipped script for an AI reader: how to derive its inputs, what it does not model, how to re-measure. Keep measured constants with their provenance.
  - Why: a script that hides its limits gives numbers an agent will over-trust.
- If the body is split into several files, keep § numbers, `#graphnode-` anchors and bibliography keys stable, and update `CONTENTS.md` and `SKILL.md`'s "How the skill is laid out" and "How to find things".

## SKILL.md

`skills/aztec-v6/SKILL.md` loads on every task, so every line costs every builder. Keep it about 100 lines. Edit it only when:

- a new kind of task needs a dispatch row, or a row's sections change;
- the body's reading conventions change (a label, a sub-bullet label, a marker, the graph format): update "How to read the body";
- the files change (a new reference file, a split, a new script): update "How the skill is laid out", "How to find things" and "Scripts";
- a rule must hold in every task (only rules whose neglect fails most tasks);
- the frontmatter `description` no longer says when to use the skill. Change it with care: it decides when the skill loads.

Dispatch rows name the task in the user's words, with their synonyms, and list sections in reading order as bare § references. Name a decision graph with "per piece of state" or "per message". `contents.py --check` fails if a link in `SKILL.md` does not resolve.
