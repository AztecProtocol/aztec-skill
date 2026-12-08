#!/usr/bin/env python3
"""Check the skill body's decision graphs written in the GraphNode format.

    python3 tools/skill-checks/graph_check.py            # exit 0 if every check passes, 1 otherwise
    python3 tools/skill-checks/graph_check.py --body F   # check another copy of the body (for testing)

The format (full-skill.md §8.2 since the 2026-11-25 pilot, §5.4 since the same day's conversion):
- a graph section is a "### N.M" subsection with a line "The graph:"; it is in the new format when it has
  "#### GraphNode: Name" headings, and is skipped (with a note) otherwise;
- under each heading come, optionally, one plain line (a provenance note), then a
  "Question (KIND): ..." bullet with KIND "yes or no", "cases" or "cases, first match";
- a leaf node (§5.4 has three) has the plain line "(leaf)" and no Question: its bullets are all "Info: ",
  and two of them, at the top level, are its leaf tags "Info: Support: ..." and "Info: Trodden: ...";
  its children are branches and information bullets. Branches start "Answer (NAME): ..." or
  "Case (NAME): ...". A branch may hold its own Question bullet with children;
  every other bullet starts "Info: ", and a leaf's two tags are "Info: Support: ..." and "Info: Trodden: ...";
- go-tos are "GoTo [Name](#graphnode-anchor)", where the anchor is GitHub's: "graphnode-" plus the name
  lowercased, every character that is not a letter, digit, space or hyphen removed, spaces to hyphens;
- the graph ends at the first plain line after a blank line ("Leaves at a glance").

Checks, per new-format graph section unless noted:
 1. each GraphNode name is unique across the whole body;
 2. every link to "#graphnode-..." anywhere in the body resolves to exactly one GraphNode heading;
 3. every node is reachable from the start node, named by the "Start at [Name](#graphnode-...)" line in the
    section's "How to use it", through the graphnode links inside nodes (GoTo links and plain references such
    as "Read [Non-owner reads](...) first"); nodes reached only through plain references are listed as a note;
 4. each node has exactly one top-level Question line (a "(leaf)" node has none), and every Question line has
    a valid KIND;
 5. branch names are unique within each node (all levels);
 6. every bullet holding a leaf tag holds both Support and Trodden, and is a branch (or is a "(leaf)" node);
 7. no level-4 heading other than "#### GraphNode:" inside a graph section;
 8. (format) every bullet in a node is a Question, a branch or starts "Info: "; every branch is a direct child
    of a Question; "yes or no" questions have only Answer branches named yes or no (optionally qualified), case
    questions only Case branches; "Case (else)" appears only under "cases, first match", as its last branch.
Standard library only.
"""

from __future__ import annotations

import re
import sys
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
BODY = REPO / "skills/aztec-v6/references/full-skill.md"
NODE_H = re.compile(r"^#### GraphNode: (.+?)\s*$")
H4 = re.compile(r"^#### ")
LINK = re.compile(r"\[([^\]]+)\]\(#(graphnode-[^)]*)\)")
GOTO = re.compile(r"\bGoTo \[([^\]]+)\]\(#(graphnode-[^)]*)\)")
START = re.compile(r"\bStart at \[([^\]]+)\]\(#(graphnode-[^)]*)\)")
BULLET = re.compile(r"^( *)- (.*)$")
QUESTION = re.compile(r"^Question \(([^)]*)\): ")
BRANCH = re.compile(r"^(Answer|Case) \(([^)]*)\): ")
KINDS = {"yes or no", "cases", "cases, first match"}


def anchor(name: str) -> str:
    return "graphnode-" + re.sub(r"[^a-z0-9 \-]", "", name.lower()).replace(" ", "-")


def subsections(lines):
    """(number, start, end) for every "### N.M" subsection; end is exclusive."""
    starts = [(i, l.split()[1]) for i, l in enumerate(lines) if l.startswith("### ")]
    out = []
    for k, (i, num) in enumerate(starts):
        end = next((j for j in range(i + 1, len(lines)) if lines[j].startswith(("### ", "## "))), len(lines))
        out.append((num, i, end))
    return out


def parse_node(lines, s, e):
    """Bullets of one node as a tree: [{text, line, kids}]. Plain lines are returned separately."""
    roots, stack, plain = [], [], []
    for i in range(s, e):
        m = BULLET.match(lines[i])
        if not m:
            if lines[i].strip():
                plain.append(i + 1)
            continue
        depth = len(m.group(1)) // 2
        it = {"text": m.group(2), "line": i + 1, "kids": [], "depth": depth}
        while stack and stack[-1]["depth"] >= depth:
            stack.pop()
        (stack[-1]["kids"] if stack else roots).append(it)
        stack.append(it)
    return roots, plain


def main() -> int:
    body = Path(sys.argv[sys.argv.index("--body") + 1]) if "--body" in sys.argv else BODY
    lines = body.read_text(encoding="utf-8").split("\n")
    errors: list[str] = []
    notes: list[str] = []

    # 1. GraphNode names unique across the body; 2. graphnode links resolve.
    heads = [(i + 1, m.group(1)) for i, l in enumerate(lines) if (m := NODE_H.match(l))]
    by_anchor = defaultdict(list)
    names = defaultdict(list)
    for ln, name in heads:
        names[name].append(ln)
        by_anchor[anchor(name)].append(name)
    for name, lns in names.items():
        if len(lns) > 1:
            errors.append(f"1 duplicate GraphNode name {name!r} at lines {lns}")
    for a, ns in by_anchor.items():
        if len(set(ns)) > 1:
            errors.append(f"2 anchor #{a} is shared by nodes {sorted(set(ns))}")
    nlinks = 0
    for i, l in enumerate(lines):
        for m in LINK.finditer(l):
            nlinks += 1
            targets = by_anchor.get(m.group(2), [])
            if len(targets) != 1:
                errors.append(f"2 line {i + 1}: link #{m.group(2)} resolves to {len(targets)} nodes")
            elif m.group(1) != targets[0]:
                errors.append(f"2 line {i + 1}: link text {m.group(1)!r} differs from its node's name {targets[0]!r}")

    checked = []
    for num, s, e in subsections(lines):
        g = next((i for i in range(s, e) if lines[i].strip() == "The graph:"), None)
        if g is None:
            continue
        node_lines = [i for i in range(g, e) if NODE_H.match(lines[i])]
        if not node_lines:
            notes.append(f"§{num}: graph section in the older nested-bullet format; skipped")
            continue
        checked.append(num)
        # 7. no other level-4 heading in the section
        for i in range(s, e):
            if H4.match(lines[i]) and not NODE_H.match(lines[i]):
                errors.append(f"7 §{num} line {i + 1}: level-4 heading that is not a GraphNode: {lines[i]!r}")
        # graph end: first plain line after a blank line, after the first node
        tail = e
        for i in range(node_lines[0] + 1, e):
            l = lines[i]
            if l.strip() and not l.startswith((" ", "-", "#")) and not lines[i - 1].strip():
                tail = i
                break
        bounds = node_lines + [tail]
        nodes = {}
        for k, hi in enumerate(node_lines):
            name = NODE_H.match(lines[hi]).group(1)
            roots, plain = parse_node(lines, hi + 1, bounds[k + 1])
            leaf = any(lines[pl - 1].strip() == "(leaf)" for pl in plain)
            nodes[name] = {"line": hi + 1, "roots": roots, "plain": plain, "goto": set(), "refs": set(), "leaf": leaf}
            if len(plain) > 1 or (plain and any(b["line"] < plain[0] for b in roots)):
                errors.append(
                    f"8 §{num} node {name!r}: plain lines {plain} (only one, directly under the heading, is allowed)"
                )

        for name, nd in nodes.items():
            where = f"§{num} node {name!r}"
            branch_names = defaultdict(list)

            def walk(items, ctx, kind=None):
                qs = [it for it in items if QUESTION.match(it["text"])]
                brs = [it for it in items if BRANCH.match(it["text"])]
                if ctx == "root" and nd["leaf"]:
                    if qs or brs:
                        errors.append(f"8 {where}: a (leaf) node has a Question or branches")
                    tags = {
                        k["text"].split(":", 2)[1].strip()
                        for k in items
                        if k["text"].startswith(("Info: Support:", "Info: Trodden:"))
                    }
                    if tags != {"Support", "Trodden"}:
                        errors.append(
                            f"6 {where}: (leaf) node has top-level tags {sorted(tags)} (needs Support and Trodden)"
                        )
                    ctx = "leafroot"
                elif ctx == "root" and len(qs) != 1:
                    errors.append(f"4 {where}: {len(qs)} top-level Question lines (need exactly 1)")
                if len(qs) > 1 and ctx != "root":
                    errors.append(f"4 {where} line {qs[1]['line']}: more than one Question among siblings")
                if ctx == "question" and not brs:
                    errors.append(f"8 {where}: Question with no child branches")
                if brs and ctx != "question":
                    errors.append(f"8 {where} line {brs[0]['line']}: branches with no parent Question")
                for b in brs:
                    typ, bname = BRANCH.match(b["text"]).groups()
                    branch_names[bname].append(b["line"])
                    if kind == "yes or no" and (typ != "Answer" or not re.match(r"^(yes|no)\b", bname)):
                        errors.append(f"8 {where} line {b['line']}: '{typ} ({bname})' under a yes-or-no Question")
                    if kind and kind.startswith("cases") and typ != "Case":
                        errors.append(f"8 {where} line {b['line']}: '{typ} ({bname})' under a cases Question")
                    if bname == "else" and (kind != "cases, first match" or b is not brs[-1]):
                        errors.append(
                            f"8 {where} line {b['line']}: Case (else) must be the last branch of a first-match Question"
                        )
                for it in items:
                    t = it["text"]
                    question = QUESTION.match(t)
                    is_branch = bool(BRANCH.match(t))
                    is_info = t.startswith("Info: ")
                    if not (question or is_branch or is_info):
                        errors.append(
                            f"8 {where} line {it['line']}: bullet is not a Question, a branch or Info: {t[:60]!r}"
                        )
                    if is_info and ctx == "root":
                        errors.append(f"8 {where} line {it['line']}: Info bullet is outside the Question")
                    for m in GOTO.finditer(t):
                        nd["goto"].add(m.group(1))
                    for m in LINK.finditer(t):
                        nd["refs"].add(m.group(1))
                    tags = {
                        k["text"].split(":", 2)[1].strip()
                        for k in it["kids"]
                        if k["text"].startswith(("Info: Support:", "Info: Trodden:"))
                    }
                    if tags:
                        if tags != {"Support", "Trodden"}:
                            errors.append(
                                f"6 {where} line {it['line']}: leaf has {sorted(tags)} (needs Support and Trodden)"
                            )
                        if not is_branch:
                            errors.append(f"6 {where} line {it['line']}: leaf tags under a bullet that is not a branch")
                    if question:
                        question_kind = question.group(1)
                        if question_kind not in KINDS:
                            errors.append(
                                f"4 {where} line {it['line']}: Question kind {question_kind!r} is not one of {sorted(KINDS)}"
                            )
                        if ctx not in {"root", "branch"}:
                            errors.append(f"8 {where} line {it['line']}: nested Question is not under a branch")
                        walk(it["kids"], "question", question_kind)
                    else:
                        walk(it["kids"], "branch" if is_branch else "info")

            walk(nd["roots"], "root")
            for bname, lns in branch_names.items():
                if len(lns) > 1:
                    errors.append(f"5 {where}: branch name {bname!r} used {len(lns)} times (lines {lns})")

        # 3. reachability from the start node named in How to use it ("Start at [Name](#graphnode-...)")
        pre = lines[s:g]
        start = next((m.group(1) for l in pre for m in START.finditer(l)), None)

        def reach(key):
            seen, todo = {start}, [start]
            while todo:
                for t in nodes[todo.pop()][key]:
                    if t in nodes and t not in seen:
                        seen.add(t)
                        todo.append(t)
            return seen

        if start is None or start not in nodes:
            errors.append(
                f"3 §{num}: no start node (a 'Start at [Name](#graphnode-...)' line in How to use it naming a node of this graph)"
            )
        else:
            by_link, by_goto = reach("refs"), reach("goto")
            for name in nodes:
                if name not in by_link:
                    errors.append(f"3 §{num}: node {name!r} cannot be reached from {start!r}")
            only_ref = [n for n in nodes if n in by_link and n not in by_goto]
            if only_ref:
                notes.append(f"§{num}: reached only through plain references, not GoTo: {', '.join(only_ref)}")
        nleaf = sum(1 for nd in nodes.values() if nd["leaf"])
        notes.append(f"§{num}: {len(nodes)} nodes ({nleaf} of them (leaf) nodes), start {start!r}")

    for n in notes:
        print("note:", n)
    print(
        f"checked graph sections: {', '.join('§' + c for c in checked) or 'none'}; "
        f"{len(heads)} GraphNode headings; {nlinks} graphnode links in the body"
    )
    if errors:
        print(f"FAIL: {len(errors)} problems (the leading number is the check)")
        for e_ in errors:
            print("  " + e_)
        return 1
    print("ok: all checks pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
