#!/usr/bin/env python3
"""Shift the numbers of a section's subsections up by one, to make room for a new subsection.

Usage: python3 tools/renumber/shift_subsections.py [--dry-run] SECTION FIRST [FILE ...]

Example: `shift_subsections.py 17 1` turns §17.1 into §17.2, §17.2 into §17.3, and so on, in the
headings ("### 17.1 ...") and in every bare reference ("§17.1"). It works from the highest number
down, so no reference is moved twice. Citation keys and #graphnode- anchors hold no § numbers and
are untouched. Only references written with a § sign move: a range written "§17.2-17.4" (second
number without §) or a deeper reference such as "§17.1.2" does not, so grep for those first.
--dry-run prints the count and changes nothing. Default file: the skill body. Run contents.py afterwards to regenerate CONTENTS.md.
Standard library only (E-editing.md, "Generated files and renumbering").
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def shift(text: str, section: int, first: int) -> tuple[str, int]:
    numbers = sorted({int(m) for m in re.findall(rf"(?:§|^### ){section}\.(\d+)\b", text, re.M)}, reverse=True)
    total = 0
    for n in numbers:
        if n < first:
            continue
        # A bare reference: "§17.3" not followed by another digit or ".digit" (so §17.3 never matches §17.30).
        ref = re.compile(rf"§{section}\.{n}(?![\d]|\.\d)")
        head = re.compile(rf"^### {section}\.{n} ", re.M)
        text, a = ref.subn(f"§{section}.{n + 1}", text)
        text, b = head.subn(f"### {section}.{n + 1} ", text)
        total += a + b
    return text, total


def main() -> int:
    args = sys.argv[1:]
    if "-h" in args or "--help" in args:
        print(__doc__)
        return 0
    dry = "--dry-run" in args
    args = [a for a in args if a != "--dry-run"]
    if len(args) < 2 or not (args[0].isdigit() and args[1].isdigit()):
        print(__doc__)
        return 2
    section, first = int(args[0]), int(args[1])
    files = [Path(p) for p in args[2:]] or [REPO / "skills/aztec-v6/references/full-skill.md"]
    for path in files:
        old = path.read_text()
        new, count = shift(old, section, first)
        if not dry:
            path.write_text(new)
        print(f"{path}: {count} replacements{' (dry run, nothing written)' if dry else ''}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
