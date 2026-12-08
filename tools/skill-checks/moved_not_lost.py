#!/usr/bin/env python3
""" "Moved, not lost": every sentence removed from the skill must still be in it, or be listed as a deliberate cut.

Why it exists: a diff shows a move as a deletion plus an addition, so a fact dropped during a rewrite, a merge or a
move is easy to miss in review, and so is information lost because it is no longer in one place. This check
answers that for every edit, whether or not the skill is ever split into several files.

    python3 tools/skill-checks/moved_not_lost.py                    # HEAD~1 against HEAD
    python3 tools/skill-checks/moved_not_lost.py --base 2b35e3e     # 2b35e3e against HEAD, as one change
    python3 tools/skill-checks/moved_not_lost.py --base A --head B  # A against B
    python3 tools/skill-checks/moved_not_lost.py A..B               # the same, as a git range
    python3 tools/skill-checks/moved_not_lost.py --worktree         # HEAD against the uncommitted working tree
    python3 tools/skill-checks/moved_not_lost.py --each 2b35e3e..HEAD   # every commit in the range, one by one
    options: --warn (always exit 0), --all (also list the units that moved, and where), --cuts FILE (extra
             deliberate-cuts file, repeatable), --threshold X (similarity needed, default 0.70),
             --repo DIR (check another clone; the tests use it)

Exit status: 0 when every removed unit is accounted for (or with --warn), 1 when any is unaccounted, 2 on a usage
or git error.

What it does
------------
1. Scope. Markdown files under skills/aztec-v6/ and skills/aztec-v6-maintainer/. Two exclusions, both checked elsewhere:
   - skills/aztec-v6/references/CONTENTS.md is generated from full-skill.md (contents.py --check keeps it current);
     its lines change with every line-range shift.
   - Files that are not Markdown (the shipped scripts) are code, run by check-all.sh; their removed lines are not
     split into units. They are still searched as places a sentence may have moved to.
2. Units. The removed lines (git diff -U0, old side) are split into sentence units. Code spans (`...`) are never
   split inside, and abbreviations such as "e.g." do not end a sentence. Lines inside fenced code blocks (as the old
   file has them) and table rows are one unit each. Units with fewer than MIN_WORDS words (labels such as "Why:",
   "(leaf)", "- Rules") are structure, not facts, and are skipped.
3. Normalising, applied to both sides before comparing: Markdown emphasis, heading marks and numbers, bullet marks,
   link targets, backticks, citation markers ([N37:674-687; D12]), § numbers (renumbering is checked by the link
   checks), the "[Author]" tag, curly quotes, dashes, case and whitespace.
4. Matching, against every searchable file of the skill folder after the change:
   - moved (exact): the normalised unit is a substring of a normalised line;
   - moved (similar S): a candidate line passes the similarity rule (SIMILAR, below the imports): enough of the
     unit's words, or of its content words, appear in that line in order (difflib.SequenceMatcher over words:
     matched words / unit words), or in that line with its two neighbours. Candidates are the 40 lines that share
     the most rare words with the unit (an inverted index), so the whole folder is searched quickly. Coverage,
     not difflib's ratio, is used because a moved sentence is often merged into a longer one; ratio punishes that.
   - cut: the unit is listed as a deliberate cut (below);
   - unaccounted: none of these. Also unaccounted: a unit matched only by similarity that carries an identifier
     in a code span (a name with an underscore, an inner capital or ::, such as `LeasedPrivateMutable`) that no
     longer appears anywhere in the skill; a renamed or dropped identifier is a change a reviewer must see.
   S is the best score of the three measures. The rule was tuned on 40 skill commits of 2026-12-03/04, with a
   precision sample.
   Not caught: a fact whose words survive but whose meaning changed (a number, a "not", a swapped condition) can
   pass as similar. This check is about loss; meaning is the reviewer's job (aztec-v6-maintainer E-editing.md).

Deliberate cuts (the format)
----------------------------
A pass that removes something on purpose says so in its notes. Any Markdown file that the change adds or modifies
(a pass's notes file, or a file given with --cuts, for example a pull request description saved to a file) may hold a heading whose text starts with "Deliberate cuts", at any level.
Every bullet under it, up to the next heading of the same or a higher level, is one cut, in one of two forms:

    ## Deliberate cuts
    - "Other partial-note permutations could make interesting future projects" (duplicate of the bullet above it)
    - skills/aztec-v6/references/full-skill.md:5120-5124 (old §20.3 project list; items moved to the issue tracker)
    - full-skill.md:812 (unverified recipe, moved to an area to explore)
    - rename `RevocablePrivateSet` to `OverlapPrivateSet`

  - A quote: the bullet starts with text in double quotes (straight or curly) or backticks. It covers every
    removed unit whose normalised text contains the quote, or is contained in it. A quote must be at least 12
    characters after normalising. Text after the closing quote is the reason, for the reader; it is not matched.
  - A line identifier: PATH:LINE or PATH:START-END, with the line numbers of the file BEFORE the change (the
    removed lines' own numbers, as `git diff` and this tool print them). PATH may be the repository path or just
    the file name when that is unique in scope. It covers every unit removed from those lines.
  - A rename: `rename `OldName` to `NewName`` (quotes or backticks; "renamed" and "as" work too). Every removed
    unit holding the old name is compared as if it held the new one, so a rename alone does not flag every line
    that mentions the name; a unit that still finds no home is reported as usual.
  A bullet in none of these forms is reported as unparsed (a warning, not a failure), so a typo is not silently ignored.

Standard library only. Written for an AI or human maintainer.
"""

from __future__ import annotations

import argparse
import difflib
import math
import re
import subprocess
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
# Include both names so historical ranges keep their original scope.
SCOPES = ("skills/aztec-v6/", "skills/aztec-v6-maintainer/", "skills/aztec/", "skills/aztec-maintainer/")
GENERATED = {scope + "references/CONTENTS.md" for scope in ("skills/aztec-v6/", "skills/aztec/")}
MIN_WORDS = 4
DEFAULT_THRESHOLD = 0.70
# The similarity rule, tuned on the skill's commits of 2026-12-03/04. A unit with no exact match counts as moved to a
# candidate line when ANY of these holds:
#   all:     at least --threshold (0.70) of all its words appear in that line, in order;
#   content: it has at least min_content content words (not stop words, crudely stemmed) and at least 0.75 of
#            them appear in that line in order (rewording that only changes small words and endings);
#   window:  the same, at least 0.80, against that line with the lines just before and after it in the same file
#            (a sentence split over two bullets, or merged into a neighbour).
# On the tuning range, the content and window rules cut the flags from 281 to 227; the cases they accept were
# rewordings on inspection, with a few borderline changes of meaning, which is why the window needs 0.80.
SIMILAR = {"all": DEFAULT_THRESHOLD, "content": 0.75, "window": 0.80, "min_content": 4}
MIN_QUOTE = 12
CANDIDATES = 40

# ---------------------------------------------------------------- git access


def git(*args: str) -> str:
    r = subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} failed: {r.stderr.strip()}")
    return r.stdout


def in_scope(path: str) -> bool:
    return path.startswith(SCOPES)


def list_files(rev: str | None) -> list[str]:
    """Every file in scope at rev (None: the working tree, tracked or not, minus ignored files)."""
    if rev is None:
        out = git("ls-files", "--cached", "--others", "--exclude-standard", "--", *SCOPES)
        return [p for p in out.splitlines() if (REPO / p).is_file()]
    return git("ls-tree", "-r", "--name-only", rev, "--", *SCOPES).splitlines()


def read(rev: str | None, path: str) -> str:
    if rev is None:
        return (REPO / path).read_text(encoding="utf-8", errors="replace")
    r = subprocess.run(["git", "show", f"{rev}:{path}"], cwd=REPO, capture_output=True)
    return r.stdout.decode("utf-8", errors="replace") if r.returncode == 0 else ""


def changed_files(base: str, head: str | None) -> list[str]:
    """Every file (any path) that the change adds or modifies."""
    args = ["diff", "--name-only", "--diff-filter=AM", base] + ([head] if head else []) + ["--"]
    return git(*args).splitlines()


HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+\d+(?:,\d+)? @@")


def removed_lines(base: str, head: str | None, path: str) -> list[tuple[int, str]]:
    """(old line number, text) for every line the change removes from path."""
    args = (
        ["diff", "--no-color", "--no-ext-diff", "--no-renames", "-U0", base] + ([head] if head else []) + ["--", path]
    )
    out, lines, old = git(*args), [], 0
    for raw in out.splitlines():
        m = HUNK.match(raw)
        if m:
            old = int(m.group(1))
            continue
        if raw.startswith("---") or raw.startswith("+++"):
            continue
        if raw.startswith("-"):
            lines.append((old, raw[1:]))
            old += 1
    return lines


# ---------------------------------------------------------------- normalising and splitting

CODE = re.compile(r"`[^`]+`")
CITE = re.compile(r"\[(?:[A-Z]\d+(?::[\d\-, ]+)?)(?:;\s*[A-Z]\d+(?::[\d\-, ]+)?)*\]")
LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
SECTION = re.compile(r"§\s?\d+(?:\.\d+)*")
HEADING = re.compile(r"^\s*#{1,6}\s+(?:\d+(?:\.\d+)*\.?\s+)?")
BULLET = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
WORD = re.compile(r"[a-z0-9_][a-z0-9_.:/\-]*[a-z0-9_]|[a-z0-9]")
ABBREV = re.compile(r"\b(e\.g|i\.e|etc|vs|cf|no|approx|incl|resp|Fig|ch|v)\.$", re.I)
STOP = set(
    """a an and are as at be been but by can could do does for from has have he her his how if in into is it
its may more most must no not of on one only or other our out so such than that the their them then there these they
this those to too up us use used uses using was we were what when where which who why will with would you your also
each every any all both same own still just""".split()
)


def normalise(text: str) -> str:
    t = text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    t = t.replace("—", "-").replace("–", "-").replace(" ", " ")
    t = HEADING.sub("", t)
    t = BULLET.sub("", t)
    t = re.sub(r"^\s*>\s?", "", t)
    t = CITE.sub(" ", t)
    t = LINK.sub(r"\1", t)
    t = SECTION.sub("§", t)
    # the author tag
    t = t.replace("[Author]", " ")
    # emphasis outside code spans; underscores stay (identifiers use them)
    parts = re.split(r"(`[^`]+`)", t)
    t = "".join(p if p.startswith("`") else p.replace("**", "").replace("*", "") for p in parts)
    t = t.replace("`", "")
    t = re.sub(r"\s+", " ", t).strip().lower()
    return t.rstrip(" .;:,")


def words(norm: str) -> list[str]:
    return WORD.findall(norm)


def significant(ws: list[str]) -> list[str]:
    return [w for w in ws if len(w) >= 3 and w not in STOP]


def stem(w: str) -> str:
    """A crude suffix strip, enough that "draws" meets "draw" and "independently" meets "independent"."""
    for suf in ("ing", "ed", "es", "s", "ly"):
        if len(w) > len(suf) + 3 and w.endswith(suf):
            return w[: -len(suf)]
    return w


def content(norm: str) -> list[str]:
    """The stemmed significant words of a normalised text, in order."""
    return [stem(w) for w in significant(words(norm))]


def coverage(a: list[str], b: list[str]) -> float:
    """Share of a's items that appear in b in the same order (difflib matching blocks)."""
    if not a:
        return 0.0
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return sum(blk.size for blk in sm.get_matching_blocks()) / len(a)


IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?:::[A-Za-z_][A-Za-z0-9_]*)*")


def identifiers(text: str) -> list[str]:
    """Identifiers inside code spans: names with an underscore, an inner capital or a path (::), 6+ characters."""
    out = []
    for span in CODE.findall(text):
        for name in IDENT.findall(span):
            if len(name) >= 6 and ("_" in name.strip("_") or "::" in name or re.search(r"[a-z][A-Z]", name)):
                out.append(name)
    return out


def split_sentences(line: str) -> list[str]:
    """Split one Markdown line into sentence units, never inside a code span."""
    spans: list[str] = []

    def keep(m: re.Match) -> str:
        spans.append(m.group(0))
        return f"\x00{len(spans) - 1}\x00"

    masked = CODE.sub(keep, line)
    pieces, start = [], 0
    for m in re.finditer(r"(?<=[.!?;])\s+(?=[\"'\[\x00A-Z§])", masked):
        if ABBREV.search(masked[start : m.start()]):
            continue
        pieces.append(masked[start : m.start()])
        start = m.end()
    pieces.append(masked[start:])
    return [re.sub(r"\x00(\d+)\x00", lambda m: spans[int(m.group(1))], p).strip() for p in pieces if p.strip()]


def fence_map(text: str) -> set[int]:
    """1-based numbers of the lines inside fenced code blocks (fence lines included)."""
    inside, out = False, set()
    for i, ln in enumerate(text.splitlines(), 1):
        if ln.lstrip().startswith("```"):
            out.add(i)
            inside = not inside
        elif inside:
            out.add(i)
    return out


# ---------------------------------------------------------------- units and the corpus


@dataclass
class Unit:
    path: str
    line: int
    text: str
    norm: str
    status: str = "unaccounted"
    where: str = ""
    score: float = 0.0
    note: str = ""
    text_renamed: str = ""
    exact: bool = False


def units_for(base: str, head: str | None) -> list[Unit]:
    out: list[Unit] = []
    for path in git(*(["diff", "--name-only", base] + ([head] if head else []) + ["--", *SCOPES])).splitlines():
        if not path.endswith(".md") or path in GENERATED:
            continue
        fences = fence_map(read(base, path))
        for ln, text in removed_lines(base, head, path):
            if ln in fences or text.lstrip().startswith("|"):
                pieces = [text.strip().strip("|").replace("|", " ")]
            else:
                pieces = split_sentences(text)
            for p in pieces:
                n = normalise(p)
                if len(words(n)) >= MIN_WORDS:
                    out.append(Unit(path, ln, p, n))
    return out


class Corpus:
    """The searchable lines of the skill folder after the change, with an inverted index of words."""

    def __init__(self, head: str | None):
        self.lines: list[tuple[str, int, str]] = []  # (path, line, normalised text)
        self.raw_text = ""
        for path in list_files(head):
            if path in GENERATED:
                continue
            text = read(head, path)
            self.raw_text += "\n" + text.lower()
            for i, ln in enumerate(text.splitlines(), 1):
                n = normalise(ln)
                if n:
                    self.lines.append((path, i, n))
        self.joined = "\n".join(n for _, _, n in self.lines)
        self.offsets, pos = [], 0
        for _, _, n in self.lines:
            self.offsets.append(pos)
            pos += len(n) + 1
        self.content = [content(n) for _, _, n in self.lines]
        self.index: dict[str, set[int]] = defaultdict(set)
        for idx, (_, _, n) in enumerate(self.lines):
            for w in set(significant(words(n))):
                self.index[w].add(idx)
        self.total = max(1, len(self.lines))

    def locate(self, offset: int) -> str:
        import bisect

        idx = bisect.bisect_right(self.offsets, offset) - 1
        p, ln, _ = self.lines[idx]
        return f"{p}:{ln}"

    def exact(self, norm: str) -> str | None:
        at = self.joined.find(norm)
        return None if at < 0 else self.locate(at)

    def best(self, norm: str) -> tuple[bool, float, str]:
        """(moved?, best score, where) for a unit with no exact match. See SIMILAR for the rule."""
        uw, uc = words(norm), content(norm)
        sig = set(significant(uw))
        if not uw or not sig:
            return False, 0.0, ""
        score: Counter = Counter()
        for w in sig:
            hits = self.index.get(w)
            if hits and len(hits) < self.total / 4:  # very common words do not pick candidates
                idf = math.log(self.total / len(hits))
                for h in hits:
                    score[h] += idf
        best, where, moved = 0.0, "", False
        for idx, _ in score.most_common(CANDIDATES):
            p, ln, n = self.lines[idx]
            all_words = coverage(uw, words(n))
            sig_words = coverage(uc, self.content[idx])
            window = self.content[idx - 1] if idx and self.lines[idx - 1][0] == p else []
            window = (
                window
                + self.content[idx]
                + (self.content[idx + 1] if idx + 1 < len(self.lines) and self.lines[idx + 1][0] == p else [])
            )
            win_words = coverage(uc, window)
            ok = all_words >= SIMILAR["all"] or (
                len(uc) >= SIMILAR["min_content"]
                and (sig_words >= SIMILAR["content"] or win_words >= SIMILAR["window"])
            )
            s = max(all_words, sig_words, win_words)
            if (ok, s) > (moved, best):
                best, where, moved = s, f"{p}:{ln}", ok
        return moved, best, where


# ---------------------------------------------------------------- deliberate cuts

CUT_HEAD = re.compile(r"^(#{1,6})\s+deliberate cuts\b", re.I)
ANY_HEAD = re.compile(r"^(#{1,6})\s")
QUOTE = re.compile(r'^(?:"([^"]+)"|“([^”]+)”|`([^`]+)`)')
_Q = r'(?:"([^"]+)"|\u201c([^\u201d]+)\u201d|`([^`]+)`)'
RENAME = re.compile(r"^renamed?:?\s+" + _Q + r"\s+(?:to|as)\s+" + _Q, re.I)
LINE_ID = re.compile(r"^`?([\w./\-]+\.md):(\d+)(?:-(\d+))?`?")


@dataclass
class Cuts:
    quotes: list[tuple[str, str]] = field(default_factory=list)  # (normalised quote, source)
    renames: list[tuple[str, str, str]] = field(default_factory=list)  # (old, new, source), as written
    ranges: list[tuple[str, int, int, str]] = field(default_factory=list)  # (path, start, end, source)
    unparsed: list[str] = field(default_factory=list)


def parse_cuts(text: str, source: str, scope_paths: list[str], cuts: Cuts) -> None:
    level = 0
    for ln in text.splitlines():
        h = ANY_HEAD.match(ln)
        if h:
            if CUT_HEAD.match(ln):
                level = len(h.group(1))
                continue
            if level and len(h.group(1)) <= level:
                level = 0
            continue
        if not level:
            continue
        b = re.match(r"^\s*[-*+]\s+(.*)$", ln)
        if not b:
            continue
        item = b.group(1).strip()
        r = RENAME.match(item)
        if r:
            old, new = (next(g for g in r.groups()[i : i + 3] if g) for i in (0, 3))
            cuts.renames.append((old, new, source))
            continue
        q = QUOTE.match(item)
        li = LINE_ID.match(item)
        if q:
            quote = normalise(next(g for g in q.groups() if g))
            if len(quote) >= MIN_QUOTE:
                cuts.quotes.append((quote, source))
            else:
                cuts.unparsed.append(f"{source}: quote too short: {item[:80]}")
        elif li:
            name, a = li.group(1), int(li.group(2))
            z = int(li.group(3) or a)
            matches = [p for p in scope_paths if p == name or p.endswith("/" + name)]
            if len(matches) != 1:
                cuts.unparsed.append(f"{source}: path {name!r} matches {len(matches)} files in scope: {item[:80]}")
            else:
                cuts.ranges.append((matches[0], a, z, source))
        else:
            cuts.unparsed.append(f"{source}: not a quote, a rename or PATH:LINE: {item[:80]}")


def find_cuts(base: str, head: str | None, extra: list[str]) -> Cuts:
    cuts = Cuts()
    scope_paths = list_files(base)
    for path in changed_files(base, head):
        if path.endswith(".md"):
            text = read(head, path)
            if re.search(r"^#{1,6}\s+deliberate cuts\b", text, re.I | re.M):
                parse_cuts(text, path, scope_paths, cuts)
    for f in extra:
        parse_cuts(Path(f).read_text(encoding="utf-8"), f, scope_paths, cuts)
    return cuts


def cut_by(u: Unit, cuts: Cuts) -> str | None:
    for path, a, z, src in cuts.ranges:
        if u.path == path and a <= u.line <= z:
            return src
    for q, src in cuts.quotes:
        if q in u.norm or u.norm in q:
            return src
    return None


# ---------------------------------------------------------------- the check


def check(base: str, head: str | None, threshold: float, extra_cuts: list[str]) -> tuple[list[Unit], Cuts]:
    SIMILAR["all"] = threshold
    units = units_for(base, head)
    cuts = find_cuts(base, head, extra_cuts)
    if not units:
        return units, cuts
    corpus = Corpus(head)
    for u in units:
        for old, new, src in cuts.renames:  # a listed rename: compare the unit as if renamed
            if old in u.text:
                u.text_renamed = u.text.replace(old, new)
                u.norm = normalise(u.text_renamed)
                u.note = f"renamed {old} to {new} as listed in {src}"
        hit = corpus.exact(u.norm)
        if hit:
            u.status, u.where, u.score, u.exact = "moved", hit, 1.0, True
            continue
        src = cut_by(u, cuts)
        if src:
            u.status, u.where = "cut", src
            continue
        moved, score, where = corpus.best(u.norm)
        u.score, u.where = score, where
        if moved:
            gone = sorted({i for i in identifiers(u.text_renamed or u.text) if i.lower() not in corpus.raw_text})
            if gone:
                u.note = "identifier no longer in the skill: " + ", ".join(f"`{i}`" for i in gone)
            else:
                u.status = "moved"
    return units, cuts


def report(label: str, units: list[Unit], cuts: Cuts, show_all: bool) -> int:
    lost = [u for u in units if u.status == "unaccounted"]
    moved = sum(u.status == "moved" for u in units)
    cut = sum(u.status == "cut" for u in units)
    summary = f"{len(units)} removed units; {moved} moved, {cut} listed as deliberate cuts, {len(lost)} unaccounted"
    print(f"{label}: {summary}")
    for msg in cuts.unparsed:
        print(f"  warning: deliberate-cuts bullet not understood: {msg}")
    for u in units:
        if u.status == "unaccounted":
            near = f"; nearest {u.where} ({u.score:.2f})" if u.where else ""
            note = f"; {u.note}" if u.note else ""
            print(f"  UNACCOUNTED {u.path}:{u.line}{near}{note}\n      {u.text[:300]}")
        elif show_all:
            how = (
                "cut, listed in"
                if u.status == "cut"
                else ("moved (exact) to" if u.exact else f"moved (similar {u.score:.2f}) to")
            )
            print(f"  {how} {u.where}  <- {u.path}:{u.line}  {u.text[:120]}")
    if lost:  # repeated last, so a caller that shows only the tail (check-all.sh) still sees it
        print(
            f'{label}: {summary}. List each deliberate cut under a "Deliberate cuts" heading in the '
            f"pass's notes (format: this tool's header), or put the text back."
        )
    return len(lost)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("range", nargs="?", help="a git range BASE..HEAD (default HEAD~1..HEAD)")
    ap.add_argument("--base", help="base revision (default HEAD~1, or HEAD with --worktree)")
    ap.add_argument("--head", help="head revision (default HEAD)")
    ap.add_argument("--worktree", action="store_true", help="compare the base with the working tree")
    ap.add_argument("--each", metavar="RANGE", help="check every commit in RANGE that touches the skill, one by one")
    ap.add_argument("--cuts", action="append", default=[], help="an extra file holding a Deliberate cuts section")
    ap.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD)
    ap.add_argument("--warn", action="store_true", help="report, but always exit 0")
    ap.add_argument("--all", action="store_true", help="also list moved and cut units")
    ap.add_argument("--repo", help="the repository to check (default: the one holding this script; tests use it)")
    a = ap.parse_args(argv)
    if a.repo:
        global REPO
        REPO = Path(a.repo).resolve()

    if a.each:
        commits = git("rev-list", "--reverse", a.each, "--", *SCOPES).split()
        total = 0
        for c in commits:
            units, cuts = check(f"{c}~1", c, a.threshold, a.cuts)
            subject = git("log", "-1", "--format=%h %s", c).strip()
            total += report(subject, units, cuts, a.all)
        print(f"\n{len(commits)} commits, {total} unaccounted units in all")
        return 0 if a.warn or total == 0 else 1

    if a.range:
        if ".." not in a.range:
            ap.error("a range must be BASE..HEAD")
        base, head = a.range.split("..", 1)
        head = head or "HEAD"
    else:
        head = None if a.worktree else (a.head or "HEAD")
        base = a.base or ("HEAD" if a.worktree else "HEAD~1")
    for rev in [base] + ([head] if head else []):
        if subprocess.run(
            ["git", "rev-parse", "-q", "--verify", f"{rev}^{{commit}}"], cwd=REPO, capture_output=True
        ).returncode:
            print(f"unknown revision: {rev}", file=sys.stderr)
            return 2
    units, cuts = check(base, head, a.threshold, a.cuts)
    lost = report(f"{base}..{head or 'working tree'}", units, cuts, a.all)
    return 0 if a.warn or lost == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
