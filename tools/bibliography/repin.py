#!/usr/bin/env python3
"""Rewrite bibliography.md so every entry points at an immutable pin.

READ THIS FIRST (written for an AI maintainer)
------------------------------------------------
The rule (2026-11-24): a bibliography entry points at a GitHub file at a
tag or commit, never at a live site or a branch. The pins themselves, and why
each was chosen, live in pins.py; this script only applies them.

What it changes
  * bibliography.md (next to full-skill.md; pins.load_bibliography) is
    re-rendered from its own entries with pins.render_bibliography: same ids,
    same sentences and flags, new tails and new group and repo headers.
    Entries are looked up by id in registry.json, so running it twice changes
    nothing. An body that still holds an inline "## Appendix B" (from
    before 2026-11-25) is refused: move it to bibliography.md first (the
    one-time split tool of 2026-11-25 is not shipped).
  * In full-skill.md it changes only line ranges listed in REMAP (cited
    ranges whose text sits at other lines in the pinned file). Every other
    cited range was checked against the pins on 2026-11-24 and still points
    at the same text (see pins.py, "Why these pins"). A REMAP entry that no
    longer occurs in the body is reported and skipped.

What it refuses
  * A line in bibliography.md that is neither an entry nor a line the renderer
    owns (a hand edit): it lists them and stops, so nothing is silently lost.
  * An entry whose id is not in registry.json, or whose key cannot be pinned.

Modes
  (default)  dry run: writes the would-be full-skill.md and bibliography.md,
             and a unified diff of both (repin-diff.txt), to --out DIR, or to
             a new temporary directory when --out is not given (so
             `check_pins.py <that dir>/full-skill.md` checks them). Nothing
             tracked is touched.
  --write    copies full-skill.md and bibliography.md to
             backups/{body,bibliography}-<YYYY-MM-DD-HHMM>-before-repin.md,
             checks each copy's sha1, prints the paths, refuses if a backup
             exists, then rewrites the files that change.
  --offline  no `gh` calls (local clones only); pins that need GitHub to
             resolve a file extension fail instead.

Run from anywhere: python3 tools/bibliography/repin.py [--write]
Afterwards run check_pins.py.
"""

import argparse
import collections
import datetime
import difflib
import hashlib
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pins  # noqa: E402

BODY = pins.BODY
BIBLIOGRAPHY = pins.BIBLIOGRAPHY

# Cited line ranges to rewrite in the body body, when a pin moves a cited
# file to a tree where the same text sits at other lines. Key (id, old range),
# value new range. Fill only after checking the text by hand.
REMAP = {
    # E2 = Galactica-corp/inference-money docs/integration.md, cited for its
    # "What each action makes public" section. At the pin (78b0d3d6a4) that
    # section is lines 182-191 (heading to last bullet, ten lines, the same
    # span as the old range); the file has 191 lines, and no commit on any
    # branch ever had 252, so 243-252 came from an unpinned copy. Checked
    # 2026-11-24.
    ("E2", "243-252"): "182-191",
}


def apply_remap(body):
    log = []
    for (eid, old), new in REMAP.items():
        a, b = "[%s:%s" % (eid, old), "[%s:%s" % (eid, new)
        a2, b2 = "; %s:%s" % (eid, old), "; %s:%s" % (eid, new)
        n = body.count(a) + body.count(a2)
        body = body.replace(a, b).replace(a2, b2)
        log.append("%s:%s -> %s:%s (%d occurrences)" % (eid, old, eid, new, n))
    return body, log


def build(text, bib_text, store):
    """(body text, bibliography.md text) -> (new body text, new
    bibliography text, report dict). Raises SystemExit on a refusal."""
    if pins.APPENDIX_HEAD in text.split("\n"):
        sys.exit(
            "refusing: full-skill.md still has an inline '%s'; move it to bibliography.md first" % pins.APPENDIX_HEAD
        )
    app = bib_text.split("\n")
    parsed, unknown = pins.parse_appendix(app)
    if unknown:
        sys.exit(
            "refusing: bibliography.md has lines this script does not own (hand edits?):\n  " + "\n  ".join(unknown)
        )
    entries, targets, errors = pins.pinned_entries(store, parsed, pins.registry_by_id())
    if errors:
        sys.exit("refusing: entries that cannot be pinned:\n  " + "\n  ".join(errors))
    new_bib = "\n".join(pins.render_bibliography(entries)) + "\n"
    new_text, remap_log = apply_remap(text)
    changed = collections.Counter()
    total = collections.Counter()
    moved = []
    old_repo = {}
    cur = None
    for l in app:  # which E repo heading each old entry sat under
        if l.startswith("#### "):
            cur = l[5:].strip()
        m = pins.ENTRY_RE.match(l)
        if m and m.group(1) == "E":
            old_repo[m.group(1) + m.group(2)] = cur
    for e in entries:
        total[e["group"]] += 1
        if e["tail"] != e["old_tail"]:
            changed[e["group"]] += 1
        if e["group"] == "E" and old_repo.get(e["id"]) not in (None, e["repo"]):
            moved.append("%s: %s -> %s" % (e["id"], old_repo[e["id"]], e["repo"]))
    kinds = collections.Counter((e["group"], targets[e["id"]].kind) for e in entries)
    return new_text, new_bib, {"changed": changed, "total": total, "remap": remap_log, "moved": moved, "kinds": kinds}


def backup(src):
    """Copy full-skill.md or bibliography.md to backups/<name>-<stamp>-before-repin.md."""
    bdir = os.path.join(pins.SKILL_REPO, "backups")
    os.makedirs(bdir, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y-%m-%d-%H%M")
    name = os.path.splitext(os.path.basename(src))[0]
    dst = os.path.join(bdir, "%s-%s-before-repin.md" % (name, stamp))
    if os.path.exists(dst):
        sys.exit("refusing: backup %s already exists; wait a minute and re-run" % dst)
    shutil.copy2(src, dst)
    h = lambda p: hashlib.sha1(open(p, "rb").read()).hexdigest()
    if h(src) != h(dst):
        sys.exit("refusing: backup sha1 does not match %s" % src)
    print("backup:", dst, "sha1", h(dst))
    return dst


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument(
        "--write",
        action="store_true",
        help="rewrite bibliography.md (and REMAP ranges in full-skill.md) in place, after backups",
    )
    ap.add_argument("--offline", action="store_true", help="no gh calls; local clones only")
    ap.add_argument(
        "--out",
        metavar="DIR",
        help="dry run: write the would-be files and repin-diff.txt here (default: a new temporary directory)",
    )
    args = ap.parse_args()

    text = open(BODY).read()
    bib_text = open(BIBLIOGRAPHY).read()
    store = pins.Store(offline=args.offline)
    new_text, new_bib, rep = build(text, bib_text, store)
    store.save()

    for g, _ in pins.GROUPS:
        if rep["total"][g]:
            ks = ", ".join("%s %d" % (k, n) for (gg, k), n in sorted(rep["kinds"].items()) if gg == g)
            print("%s: %d entries, %d tails changed (%s)" % (g, rep["total"][g], rep["changed"][g], ks))
    for m in rep["moved"]:
        print("moved repo:", m)
    for r in rep["remap"]:
        print("remapped range:", r)
    if not rep["remap"]:
        print("remapped ranges: none (REMAP is empty)")
    print("gh calls this run: %d" % store.gh_calls)

    if new_text == text and new_bib == bib_text:
        print("no change: bibliography.md already matches pins.py")
        return
    pairs = [(BODY, text, new_text), (BIBLIOGRAPHY, bib_text, new_bib)]
    if args.write:
        for path, old, new in pairs:
            if new != old:
                backup(path)
        for path, old, new in pairs:
            if new != old:
                open(path, "w").write(new)
                print("rewrote", path, len(old.encode()), "->", len(new.encode()), "bytes")
        print("next: python3 tools/bibliography/check_pins.py")
    else:
        if args.out:
            out_dir = os.path.abspath(args.out)
            os.makedirs(out_dir, exist_ok=True)
        else:
            out_dir = tempfile.mkdtemp(prefix="repin-dry-run-")
        dif = os.path.join(out_dir, "repin-diff.txt")
        d = []
        for path, old, new in pairs:
            name = os.path.basename(path)
            open(os.path.join(out_dir, name), "w").write(new)
            d += difflib.unified_diff(old.split("\n"), new.split("\n"), name, name + " (repinned)", lineterm="", n=1)
        open(dif, "w").write("\n".join(d) + "\n")
        print(
            "dry run: wrote",
            out_dir,
            "(full-skill.md, bibliography.md, repin-diff.txt)",
            "(bibliography %d -> %d bytes)" % (len(bib_text.encode()), len(new_bib.encode())),
        )


if __name__ == "__main__":
    main()
