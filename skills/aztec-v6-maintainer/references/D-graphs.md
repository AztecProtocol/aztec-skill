# D. Decision graphs

How the skill's two decision graphs are built, laid out, read and checked, and how to change them. The reasons behind the design choices are summarised in F-design-rationale.md, §4.

Contents: What the graphs are for; Where they live and what depends on them; How an agent walks them; The format; Leaves and their tags; Layout rules; Changing a graph; Worked example; Checks and review pages.

## What the graphs are for

- The body has two graphs. §5.4 picks the state variable for one piece of state; §8.2 picks the delivery rail for one message (a note, an event or a custom message), per recipient. Each ends in leaves that name one design.
- They exist so that an agent working from an app's requirements asks every question that changes the choice, in an order that lands on one design, and sees at once what that design costs: how complex it is, whether Aztec.nr ships it, and whether anyone has built it.
  - Why: the right variable or rail depends on several answers that interact (who must see the value, who writes it, how fresh a read must be, whether delivery must be proven). Prose that lists options leaves the agent to combine those answers itself, and agents combine them badly.
- They carry the maintainers' considered judgement: which designs are not recommended, which are experimental, which order to try things in, and why. Much of it exists nowhere else, so the graphs are the skill's core, not a summary of other sections.
- Builders run them inside the design cycle (§1.5): §5.4 once for every piece of state and §8.2 once for every message, then again for whatever a change touches, until a full round changes nothing. Their "How to use it" text says so; keep it saying so.
  - Why: one item's leaf can change another's premise (a delivery choice can change who must hold which state), so the graphs are walked as a set, not one item at a time.

## Where they live and what depends on them

- Each graph is one subsection of `full-skill.md` in this order:
  1. **For:** line.
  2. "How to use it": reader-facing rules for walking the graph. It must contain the words `Start at` followed by a link to the start node (§5.4: Root; §8.2: What is being sent?); `graph_check.py` finds the start node there.
  3. "For every variable" (§5.4) or "For every message" (§8.2): items that apply whatever the leaf, stated once.
  4. The line `The graph:`, then the `#### GraphNode:` nodes.
  5. The tail, which starts at the first plain line after a blank line: "Leaves at a glance", one line per leaf with its Support and Trodden tags, then "What the graph does not yet ask", the scenario axes the graph does not yet ask as questions of their own.
- "How to use it" is for builders, who read it first. It says how to read a node, where to start, what each tag means, and what the layout promises a reader; keep it accurate whenever you change the graph. Rules for building and changing the graph live here, not in the body.
  - Why: every line in the body costs every builder who reads it, and a builder walking the graph never needs the rules for extending it. The body keeps a one-line pointer to this file.
- Other places that depend on the graphs, to check when you change one:
  - `skills/aztec-v6/SKILL.md`, "How to read the body", describes the node format in one bullet. Update it if the format changes.
  - `CONTENTS.md` lists every node with its line range (regenerate it, "Checks and review pages").
  - §5.5 walks worked examples through §5.4 node by node, and §1.5's inventory-table columns name nodes. About 30 other subsections link to nodes by `#graphnode-` anchor (over 200 links, and over 400 counting the links inside the graphs).
  - The glossary and the build subsections each leaf links to.

## How an agent walks them

Keep the graphs walkable this way; this is what "How to use it" teaches, and what each change must preserve.

- An agent reaches a graph from `SKILL.md` (its "Start a task" rows name §5.4 "per piece of state" and §8.2 "per message") and gets line ranges from `CONTENTS.md`. It reads one node at a time, not the whole subsection.
  - Why: §5.4 alone is over 100 KB. Node headings and anchors let an agent read only the nodes on its path.
- At each node it reads the Question and every `Info:` bullet under it, chooses the branch that fits, reads that branch's `Info:` bullets, and follows its `GoTo` link to the next node, until it reaches a leaf.
- It refers to a branch as "Node name (branch name)", for example "Private to whom? (closed group)". Branch names are short and unique within a node so that this works.
- In §8.2 it carries values forward from node to node (the mode, "self-send", "receipt", "signed receipt", "post-quantum", the part count M), and runs the per-recipient part once per recipient. "How to use it" lists them; add any new carried value there.
- It records the path (node, answer, leaf) in the design record (§1.5, step 4), so later rounds and reviews can see why each choice was made.

## The format

The graphs use the GraphNode format. `tools/skill-checks/graph_check.py` documents it in its docstring (`head -40` of the file) and enforces it.

```
#### GraphNode: Name of the node
(optional plain line: "(leaf)", or a provenance note)
- Question (yes or no | cases | cases, first match): A real question that names its options?
  - Info: Why ask: what the answer changes.
  - Info: Underexplored: why (only if every leaf below is not in Aztec.nr or untrodden).
  - Answer (yes): the design, with its leaf fields. Build details in §N.M.
    - Info: Support: Aztec.nr ships it (`TypeName`)
    - Info: Trodden: well trodden (examples: ...)
    - Info: a limit or build detail the reader needs at this leaf.
  - Answer (no): GoTo [Other node](#graphnode-other-node)
```

- **Node.** A `#### GraphNode: Name` heading. The name is unique across the body and is usually the question in brief ("Private to whom?") or the design a `(leaf)` node describes. No other level-4 heading may appear in a graph section.
- **Plain line.** At most one, directly under the heading. `(leaf)` marks a node that is itself a leaf: it has no Question, all its bullets are `Info:`, and it carries the two tags at its top level (§5.4 has three: "Issuer inserts into the owner's set", "Private shared state" and "Bearer note"). Any other plain line is a backing note, such as "(not reviewed by anyone yet; may be weak)".
- **Question.** Exactly one top-level `Question (KIND):` bullet per node, unless it is a `(leaf)` node. KIND is one of:
  - `yes or no`: its branches are `Answer (yes…)` or `Answer (no…)`. A qualifier may follow, as in `Answer (no, but it splits)`, when an answer has several outcomes.
  - `cases`: its branches are `Case (name)`; the reader takes the one that fits.
  - `cases, first match`: the reader takes the first case that fits, and a final `Case (else)` may catch the rest. Give the reason for the order in an Info bullet ("Pick the first that fits. Why this order: …"), as almost every first-match question does.
    - Why: a reader treats an order as a ranking. The stated reason stops an order chosen for walking (constrained before unconstrained, so a walk carrying "constrained" never takes the wrong case) from reading as a recommendation.
- **Branches.** `Answer (…)` and `Case (…)` bullets, direct children of a Question. A branch either ends in a leaf (it carries the tags) or leads on with `GoTo` and a link to the next node. A branch may hold a nested Question of its own, with its own branches. Use one only for a follow-up that belongs to that branch alone; otherwise make a new node.
  - Why: a nested Question has no anchor, so no other branch can go to it and no other subsection can link to it.
- **Info bullets.** Every other bullet starts `Info: `. Info bullets under a Question apply to the whole node; Info bullets under a branch apply to that branch. Many start with a second prefix that says what kind they are. Reuse an existing one before coining another:
  - `Why ask:` (what the answer changes), `Why:` (the reason for a rule or a go-to), `Why the go-to:`, `Why this order:`;
  - `Underexplored:` (on the Question, see "Leaves and their tags");
  - `At the leaf:` (in §8.2, a build fact a branch's later leaf will need), `Build:`, `Example:`, `Uses:`, `Watch out:`, `Source:`.
- **Links.** A go-to is the word `GoTo` followed by a Markdown link whose text is the node's exact name and whose target is the node's `#graphnode-` anchor. Other mentions of a node use the same link without `GoTo`. The anchor is GitHub's: `graphnode-` plus the name in lower case, with every character that is not a letter, digit, space or hyphen removed, and spaces turned into hyphens ("Private to whom?" gives `#graphnode-private-to-whom`).
- **Marks in node text.** "Not in v6", "proposed" and "designed, not built" mark designs Aztec.nr v6 does not ship; the leaf's Support tag says the same. A design name that is only a working name (such as `IssuedMutable`) is said to be one in "How to use it". An idea no human has reviewed carries "not reviewed by anyone yet; may be weak" (C-sources.md, "Unvetted and unbuilt ideas").

## Leaves and their tags

- A leaf is a branch, or a `(leaf)` node, that carries both `Info: Support:` and `Info: Trodden:`. The checker treats a bullet with either tag as a leaf and requires both.
- What a leaf names, in its own text:
  - §5.4: the state variable (or design), `Complexity:` (low, medium, high or hard, with a reason where it is not obvious), `Nullified by:` (which of the three layers enforces who can nullify: the note type, the state variable or the contract logic, §5.6), and the subsection with its build details ("Build details in §N.M", "Required reading: §N.M").
  - §8.2: the rail, `Complexity:`, `Customise:` (what the developer must write, or "nothing"), and its build subsection.
  - Why: these are the costs a builder must know before committing to an answer, and the grilling step tells the user them before they answer (§2.1).
- **Support** says whether Aztec.nr ships the design, in one of three forms. Start the tag with these exact words, because the review-page builder counts leaves by them and counts anything else as shipped:
  - "Aztec.nr ships it" (with the types or functions in backticks);
  - "partly in Aztec.nr; missing: …";
  - "not in Aztec.nr; needs …" (and say "designed, not built" or "idea only").
- **Trodden** says whether known examples exist: "well trodden" (with examples), "thin" (one or two examples) or "untrodden" (no known example). A tag may split by form ("thin for X; untrodden with Y"). Examples count only if they exist in v6 code (test contracts, end-to-end tests, Aztec.nr's own tests, and Aztec's own app, account, fee, standard and protocol contracts), in aztec-standards, or in public ecosystem projects the skill already names (C-sources.md). Name the example (contract and function, or project), so a reader can open it.
  - Why: the two tags make the gaps visible at a glance, and they tell a builder how much they would be building and testing alone. A tag without a named example cannot be checked.
- **Underexplored.** A question whose every leaf is not in Aztec.nr or untrodden gets an `Info: Underexplored:` bullet directly under its Question, saying why ("its only leaf is not in Aztec.nr, and its other answer goes to private shared state"). The review pages highlight these nodes. A shipped but untrodden leaf still counts towards it.
- **Leaves at a glance.** Every leaf has one line in its graph's list: a short name for the design, then its Support and Trodden in short form ("ships; well trodden", "partly; thin", "not in Aztec.nr; untrodden"). No tool checks that the list matches the leaves; check it by hand whenever you add, remove or retag a leaf.
  - Why: it is the one view of every leaf's maturity, and "How to use it" and §2.1 promise it.

## Layout rules

These are the maintainers' rulings on how the graphs are laid out. F-design-rationale.md, §4, gives the history and the alternatives rejected.

- An item that could change which variable (or rail) a reader picks is a question, asked before the leaf. An item that only changes how the chosen design is built is a link at that leaf. An item that applies to every variable (or message) is one link at the start, in the "For every variable" or "For every message" list before the graph.
  - Why: the reader then meets every deciding question before choosing, and never wades through build details that do not affect the choice.
- Never end a graph, or a leaf, with a checklist: a reader must not reach a leaf and then be told to change their mind. If something found after a leaf would change the pick, add a question before the leaf.
  - Why: an earlier version of the state graph ended its leaves with a checklist, and items on it (such as whether a read must be free of side effects, so that it works inside a static call) reversed choices the reader had already made.
- Implementation topics (delivery, tagging, packing, incognito calls, upgrade layout) are links to their own subsections, not prose repeated in each leaf. A leaf keeps only the limits and facts a reader needs at that point, in a line each.
  - Why: each topic is then explained once, so it cannot drift out of step between leaves, and the graph stays short enough to follow.
- Where several paths need exactly the same questions and leaves, define the subtree once and reach it by a go-to, even if that makes a cycle. Give each such go-to a one-line reason why the paths are the same ("Why the go-to: …", or a bracketed reason after the link). Split the subtree again as soon as one path needs a distinction the others do not.
  - Why: a copied subtree drifts. A merge is right only while every path into it needs the same questions, so the one-line reason lets the next editor see when that stops being true. Whenever you change a node that go-tos point to, check each incoming go-to's reason still holds.
- Node text keeps the maintainers' considered judgement, insight, design intentions and experience, at the strength they gave them: "not recommended" stays "not recommended". Rewrite shorthand and notes-to-self in plain English, keeping every point.
  - Why: that judgement is what the graph exists to carry, while shorthand and notes-to-self confuse a reader without adding to it.
- Where a source note is unsure ("maybe", "not sure"), settle the point with the maintainers (an issue) and write the answer. Until it is settled, say in the node that the point is open, and never write it as an answer.
  - Why: an unsettled node leaves the reader to guess at the very choice the graph exists to make, and a point written as settled before it is would mislead them.
- A Question line is a real question that names its options ("Does one of the private reads below work for this use case, or is public state the only option?"), never a stub ("Which of the two builds fits?").
  - Why: the reader must be able to answer it without reading ahead.
- The order of cases must not read as a preference the sources do not hold. A `cases, first match` question says why its order is what it is.
  - Why: readers take the first-listed design as the recommended one, so an accidental order steers them (a first-match order once read as a preference for offchain delivery that no source held).
- Cover every viable design at the node where it is chosen, each with when it fits, including designs not built yet (tagged so). Never drop a branch because it is immature.
  - Why: a graph that offers only the built designs steers builders away from better ones and hides what is missing (A-writing.md, "What the skill is for").
- In Trodden tags, name only projects the skill already names (C-sources.md).
- No separate route index or summary of paths: the nodes, the anchors and "Leaves at a glance" are the navigation.
  - Why: the maintainers saw no value in a route index, and a second map of the paths would drift from the nodes.

## Changing a graph

Decide first what kind of change it is:

- **A new design for an existing choice:** a new branch (`Answer` or `Case`) at the node whose question it answers, ending in a leaf.
- **A new deciding question:** a new node, linked from the branch that leads to it. Check that it really changes the pick; if it only changes the build, it is a link at the leaf instead.
- **A build detail:** a line or link at the leaf, and the detail itself in the leaf's build subsection.
- **Something true of every variable or message:** a line in "For every variable" or "For every message".
- **Aztec shipped a design** (or an example appeared): update the leaf's Support or Trodden tag and its node text, then the parent's Underexplored mark and "Leaves at a glance" (C-sources.md, "When Aztec ships something").
- **A merge or a split** of a shared subtree: under the go-to rule in "Layout rules".

Then, for any change:

1. Read the whole node, its parent nodes, and every node that links to it (`grep -n '#graphnode-<anchor>' skills/aztec-v6/references/full-skill.md`). Read the build subsection the leaf points to.
2. Verify every claim against pinned v6 source (C-sources.md), and check who backs the design before it is offered (C-sources.md, "Who backs a point").
3. Write the change in the format above, with a unique branch name, the leaf fields, both tags with named examples, and the backing caveat if the design is unvetted. Give a new node a real question and a `Why ask:` line.
4. Put build details in the leaf's home subsection; the graph links there.
5. Update "Leaves at a glance", the Underexplored marks on every Question above the leaf, the reasons on any go-to whose target changed, and §5.5's walks if a path they take changed.
6. If you renamed a node, its anchor changed: update every link to it in the body, `SKILL.md` and this skill. Prefer not to rename; outside links and records of earlier walks use the anchors.
7. Run the checks below.

## Worked example

Suppose a later Aztec.nr release ships the overlap public variable, `OverlapPublicMutable`. Today its leaf is "Overlap window for public state (yes)" in §5.4.

1. Read the node "Overlap window for public state", its parent "Write delay for public state", §5.14, where the build details live, and §5.26, the leaf's required reading. Grep for `#graphnode-overlap-window-for-public-state` and `OverlapPublicMutable` to find every mention.
2. Confirm the type at the pinned release, and pin the source (C-sources.md).
3. In the leaf, drop "(proposed `OverlapPublicMutable`, not in v6)", and change the tag to ``- Info: Support: Aztec.nr ships it (`OverlapPublicMutable`)``. If no contract uses it yet, the Trodden tag stays "untrodden (no known example)".
4. The node's `Info: Underexplored:` line said "its only leaf is not in Aztec.nr". The leaf now ships but is still untrodden, so the node stays Underexplored; reword the reason ("its only leaf has no known example, and its other answer goes to private shared state").
5. In "Leaves at a glance", change "Overlap public variable (`OverlapPublicMutable`): not in Aztec.nr; untrodden." to "…: ships; untrodden."
6. In §5.14, move `OverlapPublicMutable` out of Build's "Not built" entry and out of Gaps in v6, and update its State of play (C-sources.md, "When Aztec ships something").
7. Run the checks below, and look at the node on the rebuilt state-graph page.

A new case follows the same steps, with the branch added under the right Question:

```
  - Case (short name): The situation this case fits, in the reader's terms: the design. Complexity: low. Nullified by: the owner's key (the state variable). Build details in §N.M.
    - Info: Support: partly in Aztec.nr; missing: …
    - Info: Trodden: thin (the one example, named)
    - Info: the limit a reader must know at this leaf.
```

## Checks and review pages

- `python3 tools/skill-checks/graph_check.py` checks both graphs. It enforces:
  1. node names unique across the body;
  2. every `#graphnode-` link resolves to exactly one node, and its link text is the node's exact name;
  3. every node is reachable from the start node named in "How to use it" (it notes nodes reached only through plain links, not `GoTo`);
  4. one top-level Question per node (none in a `(leaf)` node), with a valid kind;
  5. branch names unique within a node, at every level;
  6. a bullet with a leaf tag has both tags and is a branch, or is a `(leaf)` node;
  7. no level-4 heading other than `#### GraphNode:` in a graph section;
  8. every bullet is a Question, a branch or `Info:`; a node's top level holds only its Question (or, in a `(leaf)` node, only `Info:` bullets); every Question has branches, which sit directly under it; a nested Question sits under a branch; `yes or no` questions have only yes or no answers, case questions only cases; `Case (else)` only as the last case of a first-match question; at most one plain line, directly under the heading.
- It does not check meaning: that a question changes the pick, that tags are true, that "Leaves at a glance" and the Underexplored marks match the leaves, or that a go-to's reason still holds. Those are for you and your reviewer.
- After any change to a node, a heading or line ranges, regenerate `CONTENTS.md` with `python3 tools/skill-checks/contents.py`.
- Then run `python3 tools/skill-checks/moved_not_lost.py --worktree` and `bash tools/check-all.sh --ci`. `check-all.sh` runs `graph_check.py` and `contents.py --check`, among its other checks.
