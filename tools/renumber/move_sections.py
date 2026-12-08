#!/usr/bin/env python3
"""Move and renumber sections and subsections of the skill body, and rewrite every § reference once.

Usage:
  python3 tools/renumber/move_sections.py PLAN.json [--dry-run] [--map-out MAP.json] [--table-out TABLE.md]

READ THIS FIRST (written for an AI maintainer)
----------------------------------------------
shift_subsections.py only makes room for one new subsection. This script does any rearrangement:
moving a subsection into another section, moving a whole section, splitting a section in two. The
plan (a JSON file, example: plans/example-move-plan.json) gives the new layout as a list of new
sections, each naming the old subsections it holds, in order. From it the script builds ONE map,
old number to new number, for every section and subsection, and then rewrites every reference in
ONE pass per file. Because each reference is looked up in the map exactly once, from the old text,
no reference can move twice (the trap that forces shift_subsections.py to work from the top down).

What it does to the body (the plan's "body", normally skills/aztec-v6/references/full-skill.md):
  * Splits the body into the preamble (before "## 1."), the numbered sections (a "## N." heading
    block plus its "### N.M" subsection blocks) and the tail (from "## Appendix" on).
  * Reassembles the sections in the plan's order. Each subsection block moves verbatim; only the
    number in its "### " heading changes, plus any § references inside it (below). A section heading
    keeps its old title unless the plan gives "title" (needed when a section is split).
  * Makes sure a "## " heading has a blank line before it (a moved block may have ended without one).

What it does to every file it is given (the body, SKILL.md, the maintainer skill, tool sources):
  * Rewrites bare references: "§9", "§9.2", deeper ones such as "§9.2.1" (only the first two parts
    are mapped; the rest is kept), and ranges: "§4.8-§4.10", "§22.3 to §22.7", and "§17.2-17.4"
    (second number without §). A range whose old members no longer sit side by side is written out
    as its runs ("§9.6, §7.7, §9.7-§9.8") and reported, so a person can reword it.
  * Leaves alone a § that cites another document's section. A § straight after a number and a space
    is treated as such a reference. Each one skipped is reported.
  * Applies the plan's "overrides" first: exact snippets (per file) with their finished new text,
    for references whose right new form is not a plain lookup (a bare "§19" that meant the old
    section's testing half). Each snippet must occur exactly once; it is swapped for a placeholder
    before the general rewrite, so the override text itself is never remapped.
  * Reports references to numbers that do not exist in the old body (dangling) and leaves them.

What it never touches: citation keys ([N37:10-20]) and #graphnode- anchors (they hold no § numbers),
CONTENTS.md (regenerate it with tools/skill-checks/contents.py afterwards), and any file you do not
list. Tool code that holds a section number without § (such as "9.2" in a Python dict) is not a
reference to this script: grep the tools for the old numbers and change those by hand.

Before running it for real: back up every file it will write (cp -p plus a SHA-1 check), run with
--dry-run and read the report. Afterwards run contents.py, check-all.sh, moved_not_lost.py
--worktree and the reference check (every § reference resolves to a heading that exists).
Standard library only (E-editing.md, "Generated files and renumbering").
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

SEC_HEAD = re.compile(r"^## (\d+)\. (.*)$")
SUB_HEAD = re.compile(r"^### (\d+)\.(\d+) (.*)$")

# One § reference, optionally the start of a range. Groups:
#   s1, m1, deep1: the first reference (section, subsection or None, deeper suffix such as ".2")
#   sep, sign2, s2, m2: the range separator ("-", "–" or " to "), whether the second end has a §, and its number
# The lookbehinds skip another document's section, such as "37 §4.2" or "26b §3".
REF = re.compile(
    r"(?<!\d )(?<!\d[a-z] )"
    r"§(?P<s1>\d+)(?:\.(?P<m1>\d+))?(?P<deep1>(?:\.\d+)*)"
    r"(?:(?P<sep>\s*[-–]\s*|\s+to\s+)(?P<sign2>§?)(?P<s2>\d+)(?:\.(?P<m2>\d+))?)?"
    r"(?!\d)"
)
# Used only to report what the lookbehinds skipped.
SKIPPED = re.compile(r"(?:\d|\d[a-z]) §\d+(?:\.\d+)*")


def parse_body(text: str):
    """Split the body into preamble, sections and tail.

    Returns (preamble, sections, tail). Each section is a dict:
      num (str), title (str), head (the "## " line and everything up to the first "### "),
      subs: list of {num: "N.M", title, block (the "### " line to just before the next heading)}.
    Lines are kept with their newlines, so joining the pieces gives back the original text exactly."""
    lines = text.splitlines(keepends=True)
    first = next(i for i, l in enumerate(lines) if SEC_HEAD.match(l.rstrip("\n")) and l.startswith("## 1. "))
    tail_at = next(i for i, l in enumerate(lines) if l.startswith("## Appendix"))
    preamble = "".join(lines[:first])
    tail = "".join(lines[tail_at:])
    sections, cur, sub = [], None, None
    for l in lines[first:tail_at]:
        m = SEC_HEAD.match(l.rstrip("\n"))
        n = SUB_HEAD.match(l.rstrip("\n"))
        if m:
            cur = {"num": m.group(1), "title": m.group(2), "head": l, "subs": []}
            sections.append(cur)
            sub = None
        elif n:
            sub = {"num": f"{n.group(1)}.{n.group(2)}", "title": n.group(3), "block": l}
            if n.group(1) != cur["num"]:
                raise SystemExit(f"subsection {sub['num']} sits under section {cur['num']}")
            cur["subs"].append(sub)
        elif sub is not None:
            sub["block"] += l
        else:
            cur["head"] += l
    assert preamble + "".join(s["head"] + "".join(x["block"] for x in s["subs"]) for s in sections) + tail == text
    return preamble, sections, tail


def expand(spec: str, old_subs: dict) -> list[str]:
    """'4.1-4.4' -> ['4.1', ..., '4.4']; '10.7' -> ['10.7']. Every member must exist in the old body."""
    if "-" in spec:
        a, b = spec.split("-")
        sa, ma = a.split(".")
        sb, mb = b.split(".")
        assert sa == sb, spec
        out = [f"{sa}.{k}" for k in range(int(ma), int(mb) + 1)]
    else:
        out = [spec]
    for s in out:
        if s not in old_subs:
            raise SystemExit(f"plan names {s}, which is not in the old body")
    return out


def build_map(plan: dict, sections: list):
    """From the plan's layout, the old-to-new maps for sections and subsections, and the new layout.

    sec_map: old section number -> new section number (the new section that takes its heading).
    sub_map: old "N.M" -> new "N.M". Every old section and subsection must be placed exactly once."""
    old_subs = {x["num"]: x for s in sections for x in s["subs"]}
    old_secs = {s["num"]: s for s in sections}
    sec_map, sub_map, layout = {}, {}, []
    for entry in plan["layout"]:
        new = str(entry["num"])
        frm = entry.get("heading_from")
        if frm is not None:
            frm = str(frm)
            if frm in sec_map:
                raise SystemExit(f"section {frm}'s heading is used twice")
            sec_map[frm] = new
        elif "title" not in entry:
            raise SystemExit(f"new section {new} needs heading_from or title")
        members = [s for spec in entry["subs"] for s in expand(spec, old_subs)]
        for k, old in enumerate(members, 1):
            if old in sub_map:
                raise SystemExit(f"{old} is placed twice")
            sub_map[old] = f"{new}.{k}"
        layout.append({"num": new, "heading_from": frm, "title": entry.get("title"), "members": members})
    missing = sorted(set(old_subs) - set(sub_map), key=lambda s: tuple(map(int, s.split("."))))
    if missing:
        raise SystemExit(f"plan leaves out {missing}")
    if set(old_secs) - set(sec_map):
        raise SystemExit(f"plan gives no new home to the headings of sections {sorted(set(old_secs) - set(sec_map))}")
    return sec_map, sub_map, layout, old_subs, old_secs


def numkey(s: str):
    return tuple(int(p) for p in s.split("."))


class Rewriter:
    """Rewrites § references in one text with the maps, and collects a report."""

    def __init__(self, sec_map, sub_map):
        self.sec_map, self.sub_map = sec_map, sub_map
        # New order of every subsection, to test whether a mapped range is still contiguous.
        self.new_order = sorted(sub_map.values(), key=numkey)
        self.report = []

    def one(self, s: str, m: str | None, where: str) -> str:
        """Map one reference (section s, subsection m or None) to its new number, without the §."""
        if m is None:
            if s not in self.sec_map:
                self.report.append(f"{where}: dangling §{s} (no such section), left as is")
                return s
            return self.sec_map[s]
        key = f"{s}.{m}"
        if key not in self.sub_map:
            self.report.append(f"{where}: dangling §{key} (no such subsection), left as is")
            return key
        return self.sub_map[key]

    def range_(self, mt, where: str) -> str:
        s1, m1, sep, sign2, s2, m2 = (mt.group(k) for k in ("s1", "m1", "sep", "sign2", "s2", "m2"))
        deep = mt.group("deep1")
        # A hyphen range whose second end has no § is only a range if it is "N.M" in the same section,
        # such as "§17.2-17.4". Anything else ("§8.7, 34", "§2.1-3 users") is a single reference.
        if not sign2 and not (m1 and m2 and s1 == s2 and "to" not in sep):
            return None
        if deep or (m1 is None) != (m2 is None) or (m1 and s1 != s2):
            self.report.append(f"{where}: odd range {mt.group(0)!r}, ends mapped one by one")
            return f"§{self.one(s1, m1, where)}{deep}{sep}{sign2}{self.one(s2, m2, where)}"
        if m1 is None:  # a range of whole sections
            olds = [str(k) for k in range(int(s1), int(s2) + 1)]
            news = [self.one(o, None, where) for o in olds]
            ok = all(int(b) == int(a) + 1 for a, b in zip(news, news[1:]))
        else:
            olds = [f"{s1}.{k}" for k in range(int(m1), int(m2) + 1)]
            news = [self.one(*o.split("."), where) for o in olds]
            idx = [self.new_order.index(n) if n in self.new_order else -1 for n in news]
            ok = all(b == a + 1 for a, b in zip(idx, idx[1:])) and len({n.split(".")[0] for n in news}) == 1
        if ok:
            second = news[-1]
            return f"§{news[0]}{sep}{sign2}{second}"
        # Not contiguous any more: write the runs out and report it.
        runs, run = [], [news[0]]
        for prev, n in zip(news, news[1:]):
            same = prev.split(".")[0] == n.split(".")[0]
            if same and numkey(n)[-1] == numkey(prev)[-1] + 1:
                run.append(n)
            else:
                runs.append(run)
                run = [n]
        runs.append(run)
        text = ", ".join(f"§{r[0]}" if len(r) == 1 else f"§{r[0]}-§{r[-1]}" for r in runs)
        self.report.append(f"{where}: range {mt.group(0)!r} split into runs: {text!r}")
        return text

    def rewrite(self, text: str, where: str) -> tuple[str, int]:
        count = 0

        def sub(mt):
            nonlocal count
            count += 1
            if mt.group("sep") is not None:
                r = self.range_(mt, where)
                if r is not None:
                    return r
                # Not a range: map the first reference and keep the rest of the match as written.
                end1 = mt.end("deep1")
                return f"§{self.one(mt.group('s1'), mt.group('m1'), where)}{mt.group('deep1')}" + rewrite_rest(
                    mt.string[end1 : mt.end()]
                )
            return f"§{self.one(mt.group('s1'), mt.group('m1'), where)}{mt.group('deep1')}"

        def rewrite_rest(rest):
            # The tail of a non-range match (", 34" or "-3") holds no § reference unless it starts one.
            return REF.sub(sub, rest)

        for mt in SKIPPED.finditer(text):
            self.report.append(f"{where}: skipped {mt.group(0)!r} (another document's section)")
        return REF.sub(sub, text), count


def apply_overrides(text: str, overrides: list, path: str):
    """Swap each override snippet for a placeholder; return text and the placeholder table."""
    table = {}
    for k, o in enumerate(x for x in overrides if x["file"] == path):
        n = text.count(o["old"])
        if n != 1:
            raise SystemExit(f"override {o['old']!r} occurs {n} times in {path}; it must occur once")
        token = f"\x00OVERRIDE{k}\x00"
        text = text.replace(o["old"], token)
        table[token] = o["new"]
    return text, table


def restore(text: str, table: dict) -> str:
    for token, new in table.items():
        text = text.replace(token, new)
    assert "\x00OVERRIDE" not in text
    return text


def main() -> int:
    args = sys.argv[1:]
    if not args or "-h" in args or "--help" in args:
        print(__doc__)
        return 0
    dry = "--dry-run" in args
    map_out = args[args.index("--map-out") + 1] if "--map-out" in args else None
    table_out = args[args.index("--table-out") + 1] if "--table-out" in args else None
    plan_path = Path(args[0])
    plan = json.loads(plan_path.read_text())
    body_path = plan["body"]
    body = (REPO / body_path).read_text()
    preamble, sections, tail = parse_body(body)
    sec_map, sub_map, layout, old_subs, old_secs = build_map(plan, sections)
    rw = Rewriter(sec_map, sub_map)
    overrides = plan.get("overrides", [])

    # 1. The body: overrides out, references rewritten, blocks reassembled in the new order.
    # Overrides may sit anywhere in the body; apply them to the whole text, then split it again.
    whole, table = apply_overrides(body, overrides, body_path)
    preamble, sections, tail = parse_body(whole)
    old_subs = {x["num"]: x for s in sections for x in s["subs"]}
    old_secs = {s["num"]: s for s in sections}
    total = 0
    out = []
    t, c = rw.rewrite(preamble, f"{body_path} preamble")
    out.append(t)
    total += c
    for sec in layout:
        if sec["heading_from"] is not None:
            head = old_secs[sec["heading_from"]]["head"]
            first, rest = head.split("\n", 1)
            title = sec["title"] or SEC_HEAD.match(first).group(2)
            rest, c = rw.rewrite(rest, f"{body_path} §{sec['heading_from']} head")
            total += c
            head = f"## {sec['num']}. {title}\n" + rest
        else:
            head = f"## {sec['num']}. {sec['title']}\n\n"
        if out and not out[-1].endswith("\n\n"):
            out[-1] += "\n"
        out.append(head)
        for k, old in enumerate(sec["members"], 1):
            block = old_subs[old]["block"]
            first, rest = block.split("\n", 1)
            m = SUB_HEAD.match(first)
            rest, c = rw.rewrite(rest, f"{body_path} old §{old}")
            total += c
            out.append(f"### {sec['num']}.{k} {m.group(3)}\n" + rest)
    t, c = rw.rewrite(tail, f"{body_path} tail")
    total += c
    if not out[-1].endswith("\n\n"):
        out[-1] += "\n"
    out.append(t)
    new_body = restore("".join(out), table)
    results = {body_path: (body, new_body, total)}

    # 2. Every other file: overrides out, references rewritten in one pass, overrides back.
    for path in plan.get("files", []):
        text = (REPO / path).read_text()
        t, table = apply_overrides(text, overrides, path)
        t, c = rw.rewrite(t, path)
        results[path] = (text, restore(t, table), c)

    for path, (old, new, c) in results.items():
        changed = old != new
        if changed and not dry:
            (REPO / path).write_text(new)
        print(
            f"{path}: {c} references seen, {'changed' if changed else 'unchanged'}{' (dry run, nothing written)' if dry and changed else ''}"
        )
    print(f"\n{len(rw.report)} report lines:")
    for line in rw.report:
        print("  " + line)

    # 3. The map, for readers of older notes and issues that cite old numbers.
    full = {
        "sections": {f"§{k}": f"§{v}" for k, v in sorted(sec_map.items(), key=lambda kv: int(kv[0]))},
        "subsections": {f"§{k}": f"§{v}" for k, v in sorted(sub_map.items(), key=lambda kv: numkey(kv[0]))},
        "titles": {f"§{k}": old_subs[k]["title"] for k in sorted(sub_map, key=numkey)},
        "plan": str(plan_path),
    }
    if map_out:
        Path(map_out).write_text(json.dumps(full, indent=1, ensure_ascii=False) + "\n")
    if table_out:
        rows = ["| Old | New | Title |", "|---|---|---|"]
        for k, v in sorted(sec_map.items(), key=lambda kv: int(kv[0])):
            rows.append(f"| §{k} | §{v} | {old_secs[k]['title']} (whole section) |")
        for k in sorted(sub_map, key=numkey):
            # A changed number is in bold, so the moves stand out in a long table.
            new_num = f"§{sub_map[k]}" if k == sub_map[k] else f"**§{sub_map[k]}**"
            rows.append(f"| §{k} | {new_num} | {old_subs[k]['title']} |")
        Path(table_out).write_text("\n".join(rows) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
