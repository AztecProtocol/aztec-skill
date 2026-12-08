#!/usr/bin/env python3
"""Generate or check the skill body's section map using only the standard library."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
BODY = REPO / "skills/aztec-v6/references/full-skill.md"
CONTENTS = REPO / "skills/aztec-v6/references/CONTENTS.md"
SKILL = REPO / "skills/aztec-v6/SKILL.md"
# The maintainer skill is a separate skill beside this one; its local links are checked too.
MAINTAINER = REPO / "skills/aztec-v6-maintainer"
# Reference files next to the body that agents open only on request: (file name, what it holds and when to open it).
# CONTENTS.md lists each in a plain paragraph (never a "- [" line, which the section grep would catch), and their
# local links are checked.
ON_REQUEST = [
    (
        "alpha-network-risks.md",
        "planning for protocol faults on the alpha network. Open it only when the user asks about the risks of "
        "building on an alpha network, or once an app that will hold real value has a working proof of concept (§14.14).",
    ),
]
FENCE = re.compile(r"^```.*?^```", re.M | re.S)
HEADING = re.compile(r"^(#{2,3})\s+(.+?)\s*$")
# Decision-graph node headings ("#### GraphNode: Name", §8.2 and §5.4 since 2026-11-25). They are listed under
# their subsection; a node ends before the next heading, or before the plain paragraph line (after a
# blank line) that starts the graph's tail ("Leaves at a glance"), whichever comes first.
GRAPH_NODE = re.compile(r"^####\s+(GraphNode:\s+.+?)\s*$")
# Other level-4 headings (since 2026-11-30): the role headings in §1.2 ("#### App builders" and so on). SKILL.md's
# task table cites them as "§1.2 (App builders)", so each is listed under its subsection in exactly that form,
# and `grep -F '§1.2 (App builders)' references/CONTENTS.md` finds its line range. A role heading ends before the
# next heading of any level.
ROLE_HEADING = re.compile(r"^####\s+(?!GraphNode:)(.+?)\s*$")
ANY_HEADING = re.compile(r"^#{1,6}\s+(.+?)\s*$")
MARKDOWN_LINK = re.compile(r"\[[^]]+\]\(([^)]+)\)")
SECTION = re.compile(r"^(\d+(?:\.\d+)*)(?:\.)?\s+(.+)$")
APPENDIX = re.compile(r"^Appendix\s+([A-Z])\.\s+(.+)$")


def slug(text: str) -> str:
    """Return the GitHub-style anchor used by the headings in full-skill.md."""
    text = re.sub(r"<[^>]+>", "", text).lower()
    text = re.sub(r"[`~!@#$%^&*()+={}\[\]|\\:;\"'<>,.?/]", "", text)
    text = re.sub(r"\s+", "-", text.strip())
    return re.sub(r"-+", "-", text)


def headings(lines: list[str]) -> list[dict[str, object]]:
    found: list[dict[str, object]] = []
    for line_no, line in enumerate(lines, 1):
        match = HEADING.match(line)
        if not match:
            continue
        level = len(match.group(1))
        heading = match.group(2)
        numbered = SECTION.match(heading)
        appendix = APPENDIX.match(heading)
        if numbered:
            number, title = numbered.groups()
        elif appendix:
            number, title = appendix.groups()
        else:
            continue
        found.append(
            {
                "level": level,
                "number": number,
                "title": title,
                "heading": heading,
                "start": line_no,
                "end": len(lines),
            }
        )

    for index, item in enumerate(found):
        for later in found[index + 1 :]:
            if int(later["level"]) <= int(item["level"]):
                item["end"] = int(later["start"]) - 1
                break
    return found


def graph_nodes(lines: list[str]) -> list[dict[str, object]]:
    """Every "#### GraphNode: Name" heading with its 1-based line range."""
    nodes: list[dict[str, object]] = []
    for line_no, line in enumerate(lines, 1):
        match = GRAPH_NODE.match(line)
        if not match:
            continue
        end = len(lines)
        for j in range(line_no, len(lines)):  # j is the 0-based index of line j + 1
            text = lines[j]
            if text.startswith("#"):
                end = j
                break
            if text.strip() and not text.startswith((" ", "-", "(")) and not lines[j - 1].strip():
                end = j
                break
        while end > line_no and not lines[end - 1].strip():
            end -= 1
        nodes.append({"heading": match.group(1), "start": line_no, "end": end})
    return nodes


def role_headings(lines: list[str]) -> list[dict[str, object]]:
    """Every level-4 heading that is not a GraphNode (the §1.2 role headings), with its 1-based line range.

    A role heading's range ends on the line before the next heading of any level, with trailing blank lines
    trimmed, so `sed -n 'START,ENDp'` prints exactly that role's text.
    """
    found: list[dict[str, object]] = []
    for line_no, line in enumerate(lines, 1):
        match = ROLE_HEADING.match(line)
        if not match:
            continue
        end = len(lines)
        for j in range(line_no, len(lines)):  # j is the 0-based index of line j + 1
            if lines[j].startswith("#"):
                end = j
                break
        while end > line_no and not lines[end - 1].strip():
            end -= 1
        found.append({"heading": match.group(1), "start": line_no, "end": end})
    return found


def render(lines: list[str]) -> str:
    rows = [
        "# Contents",
        "",
        "Do not read this file whole: it is about 45 KB. Grep it for what you need, from the skill's directory:",
        "",
        # The greps below are regular expressions with escaped "[", "." and "]", so they match the entries but not
        # these instruction lines, which contain the patterns only in their escaped form.
        "- `grep '^- \\[' references/CONTENTS.md` lists the top-level sections only (24 lines).",
        "- `grep '\\[§5\\.' references/CONTENTS.md` lists the subsections of one section, here §5.",
        "- `grep '\\[§5\\.4 ' references/CONTENTS.md` gives one subsection's line range. Read those lines with `sed -n 'START,ENDp' references/full-skill.md`.",
        "- Under §5.4 and §8.2, the indented `GraphNode:` lines are the decision-graph nodes, each with its own line range.",
        "- Under §1.2, the indented role lines give each builder role's line range: `grep '(App builders)\\]' references/CONTENTS.md`.",
        "",
        "Generated from `full-skill.md` by `tools/skill-checks/contents.py`. Regenerate it after heading or line-range changes so links and ranges stay exact.",
        "",
    ]
    for name, about in ON_REQUEST:
        rows += [f"Not part of the body, loaded only on request: [{name}]({name}), {about}", ""]
    nodes = graph_nodes(lines)
    roles = role_headings(lines)
    for item in headings(lines):
        indent = "  " if item["level"] == 3 else ""
        anchor = slug(str(item["heading"]))
        rows.append(
            f"{indent}- [§{item['number']} {item['title']}](full-skill.md#{anchor}) "
            f"(lines {item['start']}-{item['end']})"
        )
        if item["level"] == 3:
            for role in roles:
                if int(item["start"]) < int(role["start"]) <= int(item["end"]):
                    rows.append(
                        f"    - [§{item['number']} ({role['heading']})](full-skill.md#{slug(str(role['heading']))}) "
                        f"(lines {role['start']}-{role['end']})"
                    )
            for node in nodes:
                if int(item["start"]) < int(node["start"]) <= int(item["end"]):
                    rows.append(
                        f"    - [{node['heading']}](full-skill.md#{slug(str(node['heading']))}) "
                        f"(lines {node['start']}-{node['end']})"
                    )
    return "\n".join(rows) + "\n"


def link_errors() -> tuple[int, list[str]]:
    checked = 0
    errors: list[str] = []
    sources = [SKILL, CONTENTS] + [
        CONTENTS.parent / name for name, _ in ON_REQUEST if (CONTENTS.parent / name).is_file()
    ]
    if MAINTAINER.is_dir():
        sources += sorted(MAINTAINER.rglob("*.md"))
    for source in sources:
        # Links inside fenced code blocks are examples, not links.
        text = FENCE.sub("", source.read_text(encoding="utf-8"))
        for target in MARKDOWN_LINK.findall(text):
            if "://" in target:
                continue
            checked += 1
            relative, separator, anchor = target.partition("#")
            destination = (source.parent / relative).resolve()
            if not destination.is_file():
                errors.append(f"{source.relative_to(REPO)}: missing {target}")
                continue
            if separator:
                anchors = {
                    slug(match.group(1))
                    for line in destination.read_text(encoding="utf-8").splitlines()
                    if (match := ANY_HEADING.match(line))
                }
                if anchor not in anchors:
                    errors.append(f"{source.relative_to(REPO)}: missing anchor {target}")
    return checked, errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="fail if CONTENTS.md is not current, or a local link in SKILL.md, CONTENTS.md, an on-request reference file or the aztec-v6-maintainer skill does not resolve",
    )
    parser.add_argument("--stdout", action="store_true", help="print the generated file instead of writing it")
    args = parser.parse_args()

    expected = render(BODY.read_text(encoding="utf-8").splitlines())
    if args.stdout:
        sys.stdout.write(expected)
        return 0
    if args.check:
        current = CONTENTS.read_text(encoding="utf-8") if CONTENTS.exists() else ""
        if current != expected:
            print(f"stale: {CONTENTS.relative_to(REPO)}")
            return 1
        checked, errors = link_errors()
        if errors:
            print("\n".join(errors))
            return 1
        print(f"ok: {CONTENTS.relative_to(REPO)}; {checked} local links and anchors")
        return 0
    CONTENTS.write_text(expected, encoding="utf-8")
    print(f"wrote {CONTENTS.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
