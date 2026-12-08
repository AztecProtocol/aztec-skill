# Decision-graph pages

This tool renders the state variable graph (§5.4) and the private log graph (§8.2) from
`skills/aztec-v6/references/full-skill.md` as standalone interactive HTML pages.

Run this command from the repository root.

```sh
python3 tools/decision-graphs/build.py
```

Open `state-graph.html` or `logs-graph.html` in the git-ignored `tools/decision-graphs/out/` directory.
Rerun the command after editing either section.

Parsing, two formats (chosen per section by whether it has `#### GraphNode:` headings):
- old format (no live section since 2026-11-25; kept for older copies): nodes are the top-level `- **Name** ...` bullets after "The graph:"; a leaf is any
  bullet with `Support:` and `Trodden:` children; map edges come from "go to / back to / then run / start at **Name**".
- GraphNode format (§8.2 and §5.4 since 2026-11-25): nodes are `#### GraphNode: Name` headings with `Question (KIND):`,
  `Answer (NAME):` / `Case (NAME):` and `Info:` bullets; a leaf is any bullet with `Info: Support:` and
  `Info: Trodden:` children (a `(leaf)` node, three in §5.4, carries them itself and has no Question); map edges
  come from `GoTo [Name](#graphnode-...)` and "then run [Name](...)".
The build prints any go-to target that names no node. `tools/skill-checks/graph_check.py` checks the GraphNode format.
