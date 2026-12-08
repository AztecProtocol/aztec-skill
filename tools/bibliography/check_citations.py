#!/usr/bin/env python3
"""Offline check of the skill's citations and bibliography. Standard library only; reads no clones, no network.

    python3 tools/bibliography/check_citations.py                    # the repository's full-skill.md and bibliography.md
    python3 tools/bibliography/check_citations.py --body F --bib B   # another pair (the tests use it)

CI runs this through tools/check-all.sh. The checks that need the source clones and `gh` (that each pinned file
exists, that each cited range fits in its file, that bibliography.md is exactly what pins.py renders) are in
check_pins.py, which a maintainer runs locally.

What it checks
--------------
1. Citations in full-skill.md: every marker such as `[N37]`, `[N37:674-687]`, `[E9:12]` or `[N37:674-687; D12]`
   names an entry that exists, and every line range starts at 1 or more and does not end before it starts.
2. Entries in bibliography.md: every line starting "- <letter><number>" parses as
   `- N37  [<path or URL tail>](<URL>)<optional note>: <sentence>`, with a group letter in DANPREFW; no number
   appears twice; every entry is cited somewhere in full-skill.md; every number is one registry.json has issued
   for that group (an entry added by hand, not through add_entry.py, has none).
3. Pins are well formed: a github.com link to a file or folder names a tag (vX.Y.Z...) or a commit (7 to 40 hex
   digits), never a branch; a compare link names two commits; a gist link names a revision; a snapshot link is a
   web.archive.org URL with a 14-digit timestamp. Entries in groups D, A, N, P and R link to GitHub. The few
   entries that cannot be pinned say so on their line ("not pinned", "nothing to pin" or "no snapshot").
4. Every § reference in full-skill.md and bibliography.md names an existing "## N." or "### N.M" heading.

The reference files that agents open only on request (ON_REQUEST, such as alpha-network-risks.md) are checked as
part of the body for 1 and 4, and their citations count as citing an entry for 2. With --body naming another file,
none are added unless given with --extra.

Exit status: 0 when all checks pass, 1 when any fails, 2 when a file is missing.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
BODY = REPO / "skills/aztec-v6/references/full-skill.md"
BIB = REPO / "skills/aztec-v6/references/bibliography.md"
# Reference files next to the body, opened only on request; their citations and § references follow the body's rules.
ON_REQUEST = [REPO / "skills/aztec-v6/references/alpha-network-risks.md"]
REGISTRY = Path(__file__).resolve().parent / "registry.json"

GROUPS = "DANPREFW"
ONE = rf"[{GROUPS}]\d+(?::\d+(?:-\d+)?)?"
MARKER = re.compile(rf"\[({ONE}(?:; {ONE})*)\]")
# A bracket that starts like a citation but does not parse as one (a typo such as "[N37:]" or "[N37 ; D2]").
NEAR_MARKER = re.compile(rf"\[[{GROUPS}]\d+[:;][^\]]*\]")
ENTRY_START = re.compile(rf"^- ([{GROUPS}])(\d+)\s")
ENTRY = re.compile(rf"^- ([{GROUPS}])(\d+)  (.+?): (\S.*)$")
LINK = re.compile(r"\[([^\]]*)\]\((https?://[^)\s]+)\)")
GITHUB_REF = re.compile(r"^https://github\.com/[^/]+/[^/]+/(blob|tree|raw)/([^/#?]+)(?:/|$)")
COMPARE = re.compile(r"^https://github\.com/[^/]+/[^/]+/compare/([0-9a-f]{7,40})\.\.\.([0-9a-f]{7,40})$")
GIST = re.compile(r"^https://gist\.github\.com/[^/]+/[0-9a-f]+/[0-9a-f]{7,40}$")
SNAPSHOT = re.compile(r"^https://web\.archive\.org/web/(\d{14})/https?://\S+$")
TAG = re.compile(r"^v\d+\.\d+\.\d+(?:[-.][0-9A-Za-z.-]+)?$")
COMMIT = re.compile(r"^[0-9a-f]{7,40}$")
UNPINNED = ("not pinned", "nothing to pin", "no snapshot")
HEADING = re.compile(r"^## (\d+)\. |^### (\d+\.\d+) ")
FENCE = re.compile(r"^```")


def strip_fences(text: str) -> str:
    """Blank out fenced code blocks, keeping line numbers."""
    out, inside = [], False
    for line in text.split("\n"):
        if FENCE.match(line):
            inside = not inside
            out.append("")
            continue
        out.append("" if inside else line)
    return "\n".join(out)


def check_link(eid: str, label: str, url: str, problems: list[str]) -> None:
    if url.startswith("https://web.archive.org/"):
        if not SNAPSHOT.match(url):
            problems.append(f"{eid}: snapshot link is not web.archive.org/web/<14-digit timestamp>/<URL>: {url}")
        return
    if url.startswith("https://gist.github.com/"):
        if not GIST.match(url):
            problems.append(f"{eid}: gist link names no revision: {url}")
        return
    if not url.startswith("https://github.com/"):
        return
    m = GITHUB_REF.match(url)
    if m:
        ref = m.group(2)
        if not (TAG.match(ref) or COMMIT.match(ref)):
            problems.append(f"{eid}: GitHub link is on {ref!r}, not a tag or commit: {url}")
        return
    if "/compare/" in url:
        if not COMPARE.match(url):
            problems.append(f"{eid}: compare link must name two commits: {url}")
        return
    if label.startswith("tracker") or "/issues" in url:
        return  # the live issue tracker, marked "nothing to pin"
    problems.append(f"{eid}: GitHub link is not a pinned file, folder, compare or gist link: {url}")


def check(body_path: Path, bib_path: Path, registry_path: Path | None, extra_paths: tuple[Path, ...] = ()) -> list[str]:
    problems: list[str] = []
    body = body_path.read_text(encoding="utf-8")
    bib = bib_path.read_text(encoding="utf-8")
    # The body first, then each on-request reference file; each is checked under its own name.
    texts = [(body_path.name, body)] + [(p.name, p.read_text(encoding="utf-8")) for p in extra_paths]

    # 1. citations
    cited: dict[str, str] = {}
    for name, text in texts:
        for n, line in enumerate(strip_fences(text).split("\n"), 1):
            for m in MARKER.finditer(line):
                for one in m.group(1).split("; "):
                    key, _, rng = one.partition(":")
                    cited.setdefault(key, f"{name}:{n}")
                    if rng:
                        a, _, b = rng.partition("-")
                        lo, hi = int(a), int(b or a)
                        if lo < 1 or hi < lo:
                            problems.append(
                                f"{name}:{n}: [{one}]: a line range must start at 1 or more and not end before it starts"
                            )
            for m in NEAR_MARKER.finditer(line):
                if not MARKER.fullmatch(m.group(0)):
                    problems.append(f"{name}:{n}: {m.group(0)!r} looks like a citation but does not parse")

    # 2. entries
    entries: dict[str, int] = {}
    numbers: dict[str, list[int]] = defaultdict(list)
    for n, line in enumerate(bib.split("\n"), 1):
        start = ENTRY_START.match(line)
        if not start:
            continue
        eid = start.group(1) + start.group(2)
        m = ENTRY.match(line)
        if not m:
            problems.append(f"bibliography.md:{n}: {eid} does not parse as '- {eid}  [tail](URL): sentence'")
            entries.setdefault(eid, n)  # still an entry, so its citations are not reported as well
            continue
        group, num, head = m.group(1), int(m.group(2)), m.group(3)
        if eid in entries:
            problems.append(f"bibliography.md:{n}: {eid} appears twice (first at line {entries[eid]})")
        entries[eid] = n
        numbers[group].append(num)
        links = LINK.findall(head)
        if not links and not any(u in head for u in UNPINNED):
            problems.append(f"bibliography.md:{n}: {eid} has no link and does not say why")
        for label, url in links:
            check_link(eid, label, url, problems)
        if group in "DANPR" and links and not links[0][1].startswith("https://github.com/"):
            problems.append(f"bibliography.md:{n}: {eid}: group {group} entries link to a pinned GitHub file")
        if group in "FW" and links and not any(u in head for u in UNPINNED):
            if not any(
                u.startswith("https://web.archive.org/") or u.startswith("https://gist.github.com/") for _, u in links
            ):
                problems.append(f"bibliography.md:{n}: {eid}: a web page needs a snapshot link, or '(no snapshot)'")

    for key in sorted(set(cited) - set(entries)):
        problems.append(f"{cited[key]}: [{key}] is cited but has no entry in bibliography.md")
    for key in sorted(set(entries) - set(cited)):
        problems.append(f"bibliography.md:{entries[key]}: {key} is never cited in full-skill.md")

    if registry_path is not None:
        try:
            registry = json.loads(registry_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            problems.append(f"registry.json: cannot read ({e})")
            registry = {}
        for group, nums in numbers.items():
            issued = set((registry.get(group) or {}).get("keys", {}).values())
            for num in sorted(set(nums) - issued):
                problems.append(
                    f"bibliography.md:{entries[group + str(num)]}: {group}{num} has no number in registry.json (add entries with add_entry.py)"
                )

    # 4. § references
    heads = set()
    for line in body.split("\n"):
        m = HEADING.match(line)
        if m:
            heads.add(m.group(1) or m.group(2))
    for name, text in texts + [("bibliography.md", bib)]:
        for ref in sorted(set(re.findall(r"§(\d+(?:\.\d+)?)", text))):
            if ref not in heads:
                problems.append(f"{name}: §{ref} matches no heading in full-skill.md")
    return list(dict.fromkeys(problems))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Offline check of the skill's citations and bibliography.")
    ap.add_argument("--body", type=Path, default=BODY)
    ap.add_argument("--bib", type=Path, default=BIB)
    ap.add_argument("--registry", type=Path, default=REGISTRY, help="registry.json ('' to skip the registry check)")
    ap.add_argument(
        "--extra",
        type=Path,
        action="append",
        help="an on-request reference file checked with the body (repeatable; default: ON_REQUEST, with the default body)",
    )
    args = ap.parse_args(argv)
    if args.extra is None:
        args.extra = [p for p in ON_REQUEST if p.is_file()] if args.body == BODY else []
    for p in (args.body, args.bib, *args.extra):
        if not p.is_file():
            print(f"error: {p} not found", file=sys.stderr)
            return 2
    registry = args.registry if str(args.registry) else None
    problems = check(args.body, args.bib, registry, tuple(args.extra))
    for p in problems:
        print(p)
    if problems:
        print(f"{len(problems)} problem(s)")
        return 1
    print("ok: every citation has an entry, every entry parses, is cited and is pinned, and every § reference exists")
    return 0


if __name__ == "__main__":
    sys.exit(main())
