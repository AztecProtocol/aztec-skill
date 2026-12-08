#!/usr/bin/env python3
"""Pointer integrity: does every § pointer in the Aztec v6 Skill land where it promises?

Written for an AI or human maintainer. Python standard library only. Mechanical: no model is called, and the
tool never edits the skill; it only reads it and writes a list.

What counts as a pointer
------------------------
Every `§N` or `§N.M` outside fenced code in these places:
  - skills/aztec-v6/references/full-skill.md (the body), including Appendix A, the Glossary;
  - skills/aztec-v6/SKILL.md (its prose and its "Start a task" table);
  - the reference files loaded only on request (ON_REQUEST_PATHS below, such as alpha-network-risks.md), whose
    § references also mean the body's sections. A file in the list that does not exist at the ref is skipped.
Recognised shapes, each recorded with its kind:
  - plain      "(§4.7)", "see §4.7", "§4.7 and §4.8"
  - label      "§5.10, Rules", "§11.6, Rules and Build", "§7.12 (Ask, How to decide)", "§16.3, R10"
               (R<n> is a numbered rule in §16.3), "§7.11 (Build, "When the owner's key can rotate")"
               (a quoted phrase after the label must appear in that subsection)
  - role       "§1.2 (App builders)": a level-4 heading inside the subsection
  - node       "§5.4, [Decompose first](#graphnode-decompose-first)": a decision-graph node anchor
  - range      "§4.7-§4.9", "§2.2 to §2.17": both ends are checked
  - glossary   the closing "(§19.5; §9.5; §3.7)" list of a Glossary entry; its promise is the entry's term
  - table      a pointer in a SKILL.md "Start a task" row; its promise is the row's Task cell

The promise
-----------
The words the pointer sits in: for a glossary list, the bold term with its aliases; for a table row, the Task
cell; otherwise the clause around the pointer (cut at sentence ends, semicolons and the edges of the
parenthesis it sits in; a pointer that is a whole parenthesis takes the clause before it). If that leaves
fewer than two content words, the whole sentence is used, then the whole line.

Verdicts (one row per pointer)
------------------------------
  ok               the target exists, and any named label, role, node or quoted phrase is in it
  missing-section  the § number matches no heading
  missing-label    the subsection exists but lacks the named block (a "**Rules**" line, or for sub-labels
                   such as Leaks, Example, Default, Background a "Leaks:" style line), role, node or phrase
  suspect          it appears to cite another document's section (SKILL.md reserves § for the body), or
                   it resolves, but the promise's content words (stop-listed, crudely stemmed) share
                   nothing with the target's title, its named block's first lines, or, with no label, the
                   subsection's first lines. A glossary list or a SKILL.md task row names a topic rather
                   than a claim, so for those the whole target subsection is compared; a range compares
                   every heading title inside it. A suspect is a hint for a person or a judged
                   run, never a failure: many are fine pointers whose target words differ.

Exit status: 1 if any missing-section or missing-label row exists, else 0. Suspects are only counted.
check-all.sh runs this in its warning tier, so a 1 there is a WARN, never a failure.

Usage
-----
  python3 tools/skill-checks/pointer_integrity.py                 # working tree; summary only
  python3 tools/skill-checks/pointer_integrity.py --ref HEAD      # read the skill as committed at HEAD
  python3 tools/skill-checks/pointer_integrity.py --tsv out.tsv   # also write every row
  python3 tools/skill-checks/pointer_integrity.py --show 20       # print the top 20 suspects by likely harm

The harm score used by --show ranks a suspect higher when it comes from a SKILL.md table row or SKILL.md
prose, from a Rules or How to decide block, or names a label, and when its promise has more content words.
"""

from __future__ import annotations

import argparse
import csv
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
BODY_PATH = "skills/aztec-v6/references/full-skill.md"
SKILL_PATH = "skills/aztec-v6/SKILL.md"
# Reference files beside the body that agents open only on request (SKILL.md, "How the skill is laid out").
ON_REQUEST_PATHS = ["skills/aztec-v6/references/alpha-network-risks.md"]

# Block labels the body uses as "**Label**" lines (skills/aztec-v6-maintainer/references/B-labels.md; body §1.1).
BLOCK_LABELS = [
    "State of play",
    "How to decide",
    "Gaps in v6",
    "Watch out",
    "Understand",
    "Practices",
    "Opinions",
    "Options",
    "Example",
    "Leaks",
    "Rules",
    "Build",
    "Test",
    "See",
    "Ask",
    "For",
]
# Sub-labels that appear as "Name:" inside bullets (or, for Leaks and Example, also as blocks).
SUB_LABELS = [
    "Background",
    "Default",
    "Tempting",
    "Fits when",
    "Ways",
    "Why",
    "Leaks",
    "Example",
    # The five parts of a State of play block, written as "- History:" bullets (B-labels.md).
    "History",
    "Tech debt today",
    "What better looks like",
    "Hard problems",
    "Research and plans",
]
# Shorthands a pointer uses for a label.
LABEL_ALIASES = {"Gaps": "Gaps in v6", "Build steps": "Build", "Build step": "Build"}
ALL_LABELS = sorted(set(BLOCK_LABELS + SUB_LABELS + list(LABEL_ALIASES)), key=len, reverse=True)

SEC = r"§(\d+(?:\.\d+)?)"
POINTER = re.compile(SEC)
# A range: "§4.7-§4.9", "§4.7–§4.9", "§2.2 to §2.17" (the second § may be missing: "§5.6-5.8").
RANGE = re.compile(SEC + r"\s*(?:-|–|—| to )\s*§?(\d+(?:\.\d+)?)")
LABEL_RX = "|".join(re.escape(l) for l in ALL_LABELS)
# A label list right after a pointer: ", Rules", ", Rules and Build", ", Rules, Options and State of play",
# ", R10", ", R2 and R8". Each item must start with a known label or be R<n>; the list stops at the first
# item that is neither (prose continuing the sentence).
LABEL_ITEM = re.compile(r"(?:" + LABEL_RX + r")\b|R\d+\b")
GRAPH_LINK = re.compile(r", (?:from )?\[([^\]]+)\]\(#([^)]+)\)")
HEADING = re.compile(r"^(#{2,4})\s+(.+?)\s*$")
NUMBERED = re.compile(r"^(\d+(?:\.\d+)?)\.?\s+(.+)$")
FENCE = re.compile(r"^\s*```")

# Words that say nothing about a topic. Kept small on purpose: a long list hides real mismatches.
STOP = set(
    """
a an the and or but nor of to in on at by for from with without into onto over under as is are was were be been
being it its this that these those there here which who whom whose what when where why how than then so such
not no never only also more most less least very much many any each every all both either neither one two
can could may might must should would will shall do does did done has have had having
your you their they them his her our we us i me my
see read below above same other another own use used uses using via per about after before
how what first then once just still even if else until while
rules practices opinions options understand build test watch out ask decide state play gaps example
leaks default background tempting why ways fits section subsection table row label block
v6 aztec skill
""".split()
)


def stem(word: str) -> str:
    """A crude stemmer: lowercase, drop common suffixes, keep at most 5 letters. Crude on purpose:
    it should join 'private'/'privacy' and 'nullifier'/'nullifying', at the cost of some false joins
    (which only make a pointer look fine, never suspect)."""
    w = word.lower()
    for suf in ("ies", "ing", "ers", "ed", "es", "er", "ly", "s"):
        if len(w) > len(suf) + 3 and w.endswith(suf):
            w = w[: -len(suf)]
            break
    return w[:5]


def content_stems(text: str) -> set[str]:
    """Content words of a piece of text, stemmed. Pointers, citations and markdown are removed first;
    code names are split on _ and case so `check_nullifier_exists` gives 'check', 'nulli', 'exist'."""
    text = re.sub(r"\[[DANPREFW]\d+[^\]]*\]", " ", text)  # citations [N37:1-4]
    text = re.sub(r"\]\([^)]*\)", "]", text)  # link targets
    text = POINTER.sub(" ", text)
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text).replace("_", " ")
    words = re.findall(r"[A-Za-z][A-Za-z0-9]+", text)
    return {stem(w) for w in words if w.lower() not in STOP and len(w) > 2}


def read(path: str, ref: str | None) -> str:
    """The file as committed at ref (git show), or the working tree's copy when ref is None."""
    if ref:
        return subprocess.run(
            ["git", "show", f"{ref}:{path}"], cwd=REPO, check=True, capture_output=True, text=True
        ).stdout
    return (REPO / path).read_text()


def slug(text: str) -> str:
    """GitHub-style heading anchor, as contents.py computes it."""
    text = re.sub(r"<[^>]+>", "", text).lower()
    text = re.sub(r"[`~!@#$%^&*()+={}\[\]|\\:;\"'<>,.?/]", "", text)
    text = re.sub(r"\s+", "-", text.strip())
    return re.sub(r"-+", "-", text)


class Body:
    """The body's numbered sections and subsections, each with its line range, its blocks and its
    level-4 headings (role headings in §1.2, GraphNode headings in §5.4 and §8.2)."""

    def __init__(self, text: str):
        self.lines = text.split("\n")
        self.secs: dict[str, dict] = {}
        order = []
        in_fence = False
        for i, line in enumerate(self.lines):
            if FENCE.match(line):
                in_fence = not in_fence
            if in_fence:
                continue
            m = HEADING.match(line)
            if not m:
                continue
            level = len(m.group(1))
            if level == 4:
                if order:
                    order[-1]["h4"].append((i, m.group(2)))
                continue
            n = NUMBERED.match(m.group(2))
            if not n:
                continue
            item = {
                "number": n.group(1),
                "title": n.group(2),
                "level": level,
                "start": i,
                "end": len(self.lines),
                "h4": [],
            }
            order.append(item)
            self.secs[item["number"]] = item
        # A heading's range ends before the next heading of the same or a higher level.
        for k, item in enumerate(order):
            for later in order[k + 1 :]:
                if later["level"] <= item["level"]:
                    item["end"] = later["start"]
                    break
        # A section's h4 list should include its subsections' (only subsections carry them in practice).
        for item in order:
            item["blocks"] = self._blocks(item)

    def _blocks(self, item: dict) -> dict[str, tuple[int, int]]:
        """'**Label**' lines inside the range, each to the next label line or heading; first one wins."""
        found: dict[str, tuple[int, int]] = {}
        starts = []
        for i in range(item["start"] + 1, item["end"]):
            m = re.match(r"^\*\*([A-Z][A-Za-z0-9 ]+?)\*\*\s*$", self.lines[i])
            if m:
                starts.append((i, m.group(1)))
            elif HEADING.match(self.lines[i]) and starts:
                starts.append((i, None))
        for k, (i, name) in enumerate(starts):
            if name is None:
                continue
            end = starts[k + 1][0] if k + 1 < len(starts) else item["end"]
            found.setdefault(name, (i, end))
        return found

    def text(self, a: int, b: int) -> str:
        return "\n".join(self.lines[a:b])

    def first_lines(self, item: dict, n: int = 12) -> str:
        """The subsection's first n content lines after its heading and For line."""
        out = []
        for line in self.lines[item["start"] + 1 : item["end"]]:
            if line.startswith("**For:**") or not line.strip():
                continue
            out.append(line)
            if len(out) >= n:
                break
        return "\n".join(out)

    def has_label(self, item: dict, label: str) -> bool:
        label = LABEL_ALIASES.get(label, label)
        if label in item["blocks"]:
            return True
        body = self.text(item["start"], item["end"])
        if re.fullmatch(r"R\d+", label):
            return re.search(r"\b" + label + r"\b", body) is not None
        if label in SUB_LABELS:
            # "Leaks:" as a sub-bullet, "**Default**:" or "Default:" inside Options, and so on.
            return re.search(r"(?:\*\*)?\b" + re.escape(label) + r"\b(?:\*\*)?\s*(?:\(|:)", body) is not None
        return False

    def label_text(self, item: dict, label: str, n: int = 10) -> str:
        """The named block's first n lines, or for a sub-label the lines that carry it."""
        label = LABEL_ALIASES.get(label, label)
        if label in item["blocks"]:
            a, b = item["blocks"][label]
            return self.text(a + 1, min(b, a + 1 + n))
        body = self.lines[item["start"] : item["end"]]
        hits = [l for l in body if re.search(r"\b" + re.escape(label) + r"\b", l)]
        return "\n".join(hits[:n])


def strip_md(s: str) -> str:
    s = re.sub(r"^\s*(?:[-*]|\d+\.)\s+", "", s)
    return s.replace("**", "").replace("`", "")


def clause_around(line: str, start: int, end: int) -> str:
    """The clause a pointer at line[start:end] sits in.

    Inside parentheses, if the parenthesis holds little but pointers and labels, the promise is the clause
    before the parenthesis; otherwise it is the parenthesis's own text. Outside, it is the text between the
    nearest '. ', '; ' or bracket edges."""
    # Find the innermost enclosing parenthesis.
    depth, open_at = 0, -1
    for i in range(start - 1, -1, -1):
        c = line[i]
        if c == ")":
            depth += 1
        elif c == "(":
            if depth == 0:
                open_at = i
                break
            depth -= 1
    if open_at >= 0:
        close_at = line.find(")", end)
        close_at = len(line) if close_at < 0 else close_at
        inner = line[open_at + 1 : close_at]
        if len(content_stems(re.sub(r"\b(?:" + LABEL_RX + r"|how|e\.g|and|see)\b", " ", inner))) >= 2:
            return clause_between(inner, start - open_at - 1)
        return clause_between(line[:open_at], open_at)
    return clause_between(line, start)


def mask_parens(text: str, pos: int) -> str:
    """Blank out (with spaces, keeping offsets) every balanced parenthesis that does not contain pos, so a
    '. ' or ';' inside an earlier aside is not taken for a clause edge, and the aside's words do not
    become part of the promise. Unbalanced brackets are left alone."""
    out = list(text)
    stack = []
    for i, c in enumerate(text):
        if c == "(":
            stack.append(i)
        elif c == ")" and stack:
            a = stack.pop()
            if not (a < pos <= i) and not stack:
                out[a : i + 1] = " " * (i + 1 - a)
    return "".join(out)


def clause_between(text: str, pos: int) -> str:
    text = mask_parens(text, pos)
    left = max(text.rfind(". ", 0, pos), text.rfind("; ", 0, pos), text.rfind("(", 0, pos), text.rfind(")", 0, pos))
    rights = [p for p in (text.find(". ", pos), text.find("; ", pos), text.find(")", pos)) if p >= 0]
    right = min(rights) if rights else len(text)
    return re.sub(r"\s{2,}", " ", text[left + 1 : right]).strip(" .;:-")


def sentence_around(line: str, pos: int) -> str:
    left = line.rfind(". ", 0, pos)
    right = line.find(". ", pos)
    return line[left + 1 : right if right >= 0 else len(line)].strip()


def glossary_term(line: str) -> str | None:
    m = re.match(r"^- \*\*(.+?)\*\*", line)
    return m.group(1) if m else None


def extract(file: str, text: str, body: Body, in_body: bool):
    """Yield one dict per pointer in text."""
    lines = text.split("\n")
    sub, block = "", ""
    in_fence = False
    in_glossary = False
    for i, line in enumerate(lines):
        if FENCE.match(line):
            in_fence = not in_fence
        if in_fence:
            continue
        h = HEADING.match(line)
        if h:
            n = NUMBERED.match(h.group(2))
            if n and len(h.group(1)) <= 3:
                sub, block = n.group(1), ""
            if h.group(2).startswith("Appendix A"):
                in_glossary, sub = True, "Glossary"
            elif h.group(2).startswith("Appendix"):
                in_glossary = False
            continue
        bm = re.match(r"^\*\*([A-Z][A-Za-z0-9 ]+?)\*\*\s*$", line)
        if bm:
            block = bm.group(1)
            continue
        if "§" not in line:
            continue
        loc_where = f"§{sub}" if sub and sub != "Glossary" else sub
        location = (
            f"{Path(file).name}:{i + 1}" + (f" {loc_where}" if loc_where else "") + (f" {block}" if block else "")
        )

        # The whole-line promise for glossary entries and table rows.
        fixed_promise, kind_override = None, None
        term = glossary_term(line) if in_glossary else None
        is_row = line.startswith("|") and not in_body
        if is_row:
            cells = [c.strip() for c in line.strip("|").split("|")]
            if len(cells) >= 2 and "§" in cells[1]:
                fixed_promise, kind_override = cells[0], "table"
        # The closing bracket list of a glossary entry: "(§19.5; §9.5; §3.7)" at the end of the line.
        gl_span = None
        if term:
            m = re.search(r"\(([^()]*§[^()]*)\)\s*$", line)
            if m:
                gl_span = (m.start(), m.end())

        taken = set()
        for rm in RANGE.finditer(line):
            a, b = rm.group(1), rm.group(2)
            if "." in a and "." not in b:  # "§5.6-8" is not used; skip odd shapes
                continue
            taken.update(range(rm.start(), rm.end()))
            promise = fixed_promise or clause_around(line, rm.start(), rm.end())
            yield dict(
                file=file,
                line=i + 1,
                location=location,
                block=block,
                kind="range",
                pointer=rm.group(0),
                targets=[a, b],
                labels=[],
                extra=None,
                promise=promise,
                sentence=sentence_around(line, rm.start()),
                line_text=line,
            )
        for pm in POINTER.finditer(line):
            if pm.start() in taken:
                continue
            num = pm.group(1)
            after = line[pm.end() :]
            labels, extra, kind = [], None, "plain"
            consumed = 0
            # ", Rules and Build" / ", R10" / " (Ask, How to decide)" / ", [Node](#anchor)"
            gm = GRAPH_LINK.match(after)
            if gm:
                kind, extra, consumed = "node", ("anchor", gm.group(2)), gm.end()
            else:
                pm2 = re.match(r" \(([^()]*)\)", after)
                lm = re.match(r",? ", after)
                seg_start = None
                if pm2:
                    inner = pm2.group(1)
                    if body and num in body.secs and any(t == inner for _, t in body.secs[num]["h4"]):
                        kind, extra, consumed = "role", ("role", inner), pm2.end()
                    elif LABEL_ITEM.match(inner):
                        seg_start = after.index("(") + 1
                elif lm and after.startswith(", "):
                    seg_start = 2
                if seg_start is not None:
                    rest = after[seg_start:]
                    pos = 0
                    while True:
                        im = LABEL_ITEM.match(rest, pos)
                        if not im:
                            break
                        labels.append(im.group(0))
                        pos = im.end()
                        sep = re.match(r"(?:,| and|;)\s*", rest[pos:])
                        if not sep:
                            break
                        pos += sep.end()
                    if labels:
                        kind = "label"
                        consumed = seg_start + pos
                        # A quoted phrase straight after the labels names a spot inside the block.
                        qm = re.match(r'\s*"([^"]{4,80})"', rest[pos:])
                        if qm:
                            extra = ("phrase", qm.group(1))
            if gl_span and gl_span[0] <= pm.start() < gl_span[1]:
                kind = "glossary"
            if kind_override:
                kind = kind_override if kind in ("plain",) else kind
            if term and kind == "glossary":
                promise = term
            elif fixed_promise:
                promise = fixed_promise
            else:
                promise = clause_around(line, pm.start(), pm.end() + consumed)
                # The pointer and its labels are not part of what it promises.
                promise = promise.replace((pm.group(0) + after[:consumed]).rstrip(" ,;"), " ")
            if len(content_stems(promise)) < 2 and not term:
                promise = sentence_around(line, pm.start())
                if len(content_stems(promise)) < 2:
                    promise = line
            # A reference that appears to cite another document's section is suspect (see judge()).
            foreign = (
                re.search(
                    r"\b(?:reader )?notes? \d+(?:\s*(?:§[\d.]+|,|and|\d+))*\s*$",
                    line[max(0, pm.start() - 60) : pm.start()],
                    re.I,
                )
                is not None
            )
            yield dict(
                file=file,
                line=i + 1,
                location=location,
                block=block,
                kind=kind,
                foreign=foreign,
                pointer=(pm.group(0) + after[:consumed]).strip(),
                targets=[num],
                labels=labels,
                extra=extra,
                promise=re.sub(r"\s{2,}", " ", strip_md(promise)).strip(),
                sentence=sentence_around(line, pm.start()),
                line_text=line,
            )


def judge(p: dict, body: Body) -> tuple[str, str, str]:
    """Return (target description, verdict, reason)."""
    missing = [t for t in p["targets"] if t not in body.secs]
    if missing:
        return (
            ", ".join("§" + t for t in p["targets"]),
            "missing-section",
            "no heading for " + ", ".join("§" + t for t in missing),
        )
    item = body.secs[p["targets"][0]]
    target = f"§{item['number']} {item['title']}"
    if p["kind"] == "range":
        last = body.secs[p["targets"][1]]
        target += f" .. §{last['number']} {last['title']}"
        # A range is fine if both ends exist; its topic words are compared with every title in it.
        lo, hi = item["start"], last["end"]
        target_words = content_stems(" ".join(s["title"] for s in body.secs.values() if lo <= s["start"] < hi))
    else:
        target_words = content_stems(item["title"])
    for label in p["labels"]:
        if not body.has_label(item, label):
            return target, "missing-label", f"no {LABEL_ALIASES.get(label, label)} in §{item['number']}"
    if p["extra"]:
        what, value = p["extra"]
        sub_text = body.text(item["start"], item["end"])
        if what == "role" and not any(t == value for _, t in item["h4"]):
            return target, "missing-label", f"no '#### {value}' in §{item['number']}"
        if what == "anchor" and not any(slug(t) == value for _, t in item["h4"]):
            return target, "missing-label", f"no heading with anchor #{value} in §{item['number']}"
        if what == "phrase" and value.lower() not in sub_text.lower():
            return target, "missing-label", f'phrase "{value}" not in §{item["number"]}'
    if p["labels"]:
        target += " / " + ", ".join(p["labels"])
        for label in p["labels"]:
            target_words |= content_stems(body.label_text(item, label))
    elif p["extra"] and p["extra"][0] in ("role", "anchor"):
        target_words |= content_stems(p["extra"][1].replace("-", " "))
        target_words |= content_stems(body.first_lines(item))
    elif p["kind"] in ("table", "glossary"):
        # A task row or a glossary list names a topic, not a claim: the target need only mention it
        # somewhere, so the whole subsection (or section) is compared, not just its opening.
        target_words |= content_stems(body.text(item["start"], item["end"]))
    else:
        target_words |= content_stems(body.first_lines(item))
        if item["level"] == 2:  # a whole section: its subsection titles describe it
            for s in body.secs.values():
                if s["number"].startswith(item["number"] + "."):
                    target_words |= content_stems(s["title"])
    if p.get("foreign"):
        return target, "suspect", "reads as another document's section, but § means the body"
    promise_words = content_stems(p["promise"])
    if promise_words and not (promise_words & target_words):
        return target, "suspect", "promise shares no content word with the target's title or first lines"
    return target, "ok", ""


def harm(p: dict) -> int:
    """Rough rank for suspects: where a wrong pointer misleads most."""
    score = 0
    if p["kind"] == "table" or (p["file"].endswith("SKILL.md") and p["line_text"].startswith("|")):
        score += 60
    elif p["file"].endswith("SKILL.md"):
        score += 45
    score += {
        "Rules": 40,
        "How to decide": 30,
        "Options": 25,
        "Practices": 20,
        "Ask": 20,
        "Watch out": 15,
        "Build": 10,
    }.get(p["block"], 0)
    if p["labels"]:
        score += 15
    if p["kind"] == "glossary":
        score += 10
    score += min(len(content_stems(p["promise"])), 10)
    return score


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--ref", help="read the skill at this git ref (e.g. HEAD) instead of the working tree")
    ap.add_argument("--tsv", help="write every pointer as a TSV row to this path")
    ap.add_argument("--show", type=int, default=0, metavar="N", help="print the top N suspects by likely harm")
    args = ap.parse_args()

    body_text = read(BODY_PATH, args.ref)
    body = Body(body_text)
    rows = []
    sources = [(BODY_PATH, body_text, True), (SKILL_PATH, read(SKILL_PATH, args.ref), False)]
    for path in ON_REQUEST_PATHS:
        try:
            sources.append((path, read(path, args.ref), False))
        except (OSError, subprocess.CalledProcessError):
            continue  # not in this checkout or at this ref
    for path, text, in_body in sources:
        for p in extract(path, text, body, in_body):
            p["target"], p["verdict"], p["reason"] = judge(p, body)
            p["harm"] = harm(p) if p["verdict"] == "suspect" else 0
            rows.append(p)

    if args.tsv:
        with open(args.tsv, "w", newline="") as f:
            w = csv.writer(f, delimiter="\t", lineterminator="\n")
            w.writerow(["location", "kind", "pointer", "promise", "target", "verdict", "reason", "harm"])
            for p in rows:
                w.writerow(
                    [
                        p["location"],
                        p["kind"],
                        p["pointer"],
                        p["promise"][:300],
                        p["target"],
                        p["verdict"],
                        p["reason"],
                        p["harm"] or "",
                    ]
                )

    counts: dict[str, int] = {}
    for p in rows:
        counts[p["verdict"]] = counts.get(p["verdict"], 0) + 1
    kinds: dict[str, int] = {}
    for p in rows:
        kinds[p["kind"]] = kinds.get(p["kind"], 0) + 1
    print(f"pointers: {len(rows)} ({', '.join(f'{k} {v}' for k, v in sorted(kinds.items()))})")
    print(
        "verdicts: "
        + ", ".join(f"{k} {counts.get(k, 0)}" for k in ("ok", "missing-section", "missing-label", "suspect"))
    )
    hard = [p for p in rows if p["verdict"] in ("missing-section", "missing-label")]
    for p in hard:
        print(f"{p['verdict'].upper():16} {p['location']}  {p['pointer']}  ({p['reason']})")
    if args.show:
        sus = sorted((p for p in rows if p["verdict"] == "suspect"), key=lambda p: -p["harm"])[: args.show]
        print(f"\ntop {len(sus)} suspects by likely harm:")
        for p in sus:
            print(f"  [{p['harm']}] {p['location']}  {p['pointer']} -> {p['target']}  | promise: {p['promise'][:120]}")
    return 1 if hard else 0


if __name__ == "__main__":
    sys.exit(main())
