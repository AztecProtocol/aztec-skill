#!/usr/bin/env python3
"""Check that every bibliography entry (bibliography.md) points at a pinned target
that exists, and that every cited line range in full-skill.md, and in the reference files loaded on request
(pins.ON_REQUEST), fits inside the pinned file.

READ THIS FIRST (written for an AI maintainer)
------------------------------------------------
Run it after adding or re-pinning entries (add_entry.py, repin.py), and before merging a change to citations:

    python3 tools/bibliography/check_pins.py                 # full-skill.md + bibliography.md
    python3 tools/bibliography/check_pins.py FILE            # a body elsewhere, e.g. a dry-run copy:
                                                             # reads the bibliography.md next to FILE, or
                                                             # FILE's inline Appendix B (old backups)
    python3 tools/bibliography/check_pins.py --fetch         # no clones needed: read every pinned file over HTTPS
    python3 tools/bibliography/check_pins.py --fetch --changed-since origin/main
                                                             # only the entries and citations changed since the
                                                             # merge base with that ref (what CI runs on a PR)
    python3 tools/bibliography/check_pins.py --web           # also HEAD-check live and archive.org URLs
    python3 tools/bibliography/check_pins.py --offline       # local clones only, no network

Where pinned files come from: by default a local clone when it has the commit (pins.LOCAL_CLONES, looked for
under $AZTEC_SKILL_CLONES or the folder holding this repository), else the gh CLI. With --fetch, no clone and no
gh: each file is read from raw.githubusercontent.com at its pinned commit, and directories and commits through
the GitHub API, with GITHUB_TOKEN (or GH_TOKEN) when set. Pins name commits, so what is read cannot change.

What it checks (each failure is printed; exit status 1 if any):
  1. Drift: bibliography.md is exactly what pins.py renders from its entries
     (pins.render_bibliography; for an old body with an inline Appendix B,
     pins.render_appendix(inline=True)). A
     difference means a hand edit or a stale pin: run repin.py (dry run) and
     read the diff.
  2. Every pinned file or directory exists at its commit: `git cat-file` in
     the local clone when it has the commit (pins.LOCAL_CLONES), else
     `gh api repos/<o>/<r>/contents/<path>?ref=<sha>`.
  3. Every tag used in a URL still points at the commit recorded in pins.py
     (`git ls-remote`, one call per tag). A moved tag would silently change
     what the link shows.
  4. Every cited range [X##:a-b] has b <= the number of lines in the pinned
     file (and the target is a file, not a directory).
  5. Pull-request pins: both commits of compare/<base>...<head> exist.
  6. F/W: each entry has a snapshot or says "(no snapshot)"; with --web the
     live and snapshot URLs answer HTTP 2xx/3xx.

Warnings (printed, not failures): live-by-nature entries (the issue tracker),
repos that could not be pinned, repos that exist only as local clones, and F/W
pages without a snapshot.

Speed: answers are cached per (repo, commit) under ~/.cache/aztec-skills-bibliography/, or
$BIBLIOGRAPHY_CACHE_DIR (commits never change, so a cached "exists" never expires). A warm run makes only the
ls-remote tag checks. The summary line counts gh and HTTPS calls and the time taken.
"""

import argparse
import collections
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pins  # noqa: E402


def ls_remote_tag(repo, tag):
    """Commit a remote tag points at (peeled), or None."""
    r = subprocess.run(
        ["git", "ls-remote", "https://github.com/%s.git" % repo, "refs/tags/%s" % tag, "refs/tags/%s^{}" % tag],
        capture_output=True,
        text=True,
    )
    if r.returncode != 0:
        return None
    rows = dict((ref, sha) for sha, ref in (l.split("\t") for l in r.stdout.strip().split("\n") if "\t" in l))
    return rows.get("refs/tags/%s^{}" % tag) or rows.get("refs/tags/%s" % tag)


ENTRY_ID = re.compile(r"^\+- ([DANPREFW]\d+)  ")
# A change to any of these can change every rendered entry, so --changed-since then checks everything.
PIN_SOURCES = ("tools/bibliography/pins.py", "tools/bibliography/registry.json", "tools/bibliography/sentences.json")


def git_out(*args):
    r = subprocess.run(["git", "-C", pins.SKILL_REPO, *args], capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit("FAIL git %s: %s" % (" ".join(args), r.stderr.strip()))
    return r.stdout


def changed_since(ref, body_path, bib_path):
    """(check everything?, entry ids to check, bibliography changed?) for the change from merge-base(ref) to the tree."""
    base = git_out("merge-base", ref, "HEAD").strip()
    rel = lambda p: os.path.relpath(os.path.abspath(p), pins.SKILL_REPO)  # noqa: E731
    files = set(git_out("diff", "--name-only", base, "--").split())
    if files & set(PIN_SOURCES):
        return True, set(), True
    ids = set()
    bib_changed = rel(bib_path) in files
    if bib_changed:
        for line in git_out("diff", "-U0", base, "--", rel(bib_path)).split("\n"):
            m = ENTRY_ID.match(line)
            if m:
                ids.add(m.group(1))
    if rel(body_path) in files:
        for line in git_out("diff", "-U0", base, "--", rel(body_path)).split("\n"):
            if line.startswith("+") and not line.startswith("+++"):
                for grp in pins.CITE_RE.findall(line):
                    ids.update(one.split(":")[0] for one in grp.split("; "))
    return False, ids, bib_changed


def http_ok(url):
    r = subprocess.run(
        ["curl", "-s", "-o", "/dev/null", "-I", "-L", "--max-time", "30", "-w", "%{http_code}", url],
        capture_output=True,
        text=True,
    )
    return r.stdout.strip()[:1] in ("2", "3"), r.stdout.strip()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("file", nargs="?", default=pins.BODY)
    ap.add_argument("--web", action="store_true", help="also HEAD-check live and archive.org URLs")
    ap.add_argument("--offline", action="store_true", help="local clones only; skip GitHub and tag checks")
    ap.add_argument("--fetch", action="store_true", help="no clones or gh: read pinned files over HTTPS (GITHUB_TOKEN)")
    ap.add_argument(
        "--changed-since", metavar="REF", help="check only entries and citations changed since the merge base with REF"
    )
    args = ap.parse_args()
    if args.offline and args.fetch:
        sys.exit("--offline and --fetch exclude each other")

    started = time.monotonic()
    text = open(args.file).read()
    store = pins.Store(offline=args.offline, fetch=args.fetch)
    fails, warns = [], []

    try:
        bib = pins.load_bibliography(text, args.file)
    except pins.PinError as x:
        sys.exit("FAIL %s" % x)
    where = "Appendix B (inline)" if bib.inline else bib.path
    print("bibliography:", where)
    app = bib.lines
    parsed, unknown = pins.parse_appendix(app)
    fails += ["bibliography line not owned by the renderer: %r" % l for l in unknown]
    everything, only, drift = True, set(), True
    if args.changed_since:
        everything, only, drift = changed_since(args.changed_since, args.file, bib.path or args.file)
        if not everything and not only and not drift:
            print(
                "no change to the bibliography, its pins or the citations since %s: nothing to check"
                % args.changed_since
            )
            sys.exit(0)
        if not everything:
            print("checking %d changed entries%s" % (len(only), " and the rendering" if drift else ""))
    if not everything and not drift:
        parsed = [e for e in parsed if e["id"] in only]
    entries, targets, errors = pins.pinned_entries(store, parsed, pins.registry_by_id())
    fails += errors
    if not everything:
        targets = {k: v for k, v in targets.items() if k in only}

    # 1. drift
    if drift:
        rendered = pins.render_appendix(entries, inline=True) if bib.inline else pins.render_bibliography(entries)
        current = list(app)
        while current and current[-1] == "":
            current.pop()
        if rendered != current:
            diff = [l for l in set(rendered) ^ set(current)]
            fails.append(
                "%s differs from what pins.py renders (%d lines differ); run repin.py and read the diff"
                % (where, len(diff))
            )

    # 2-5. targets and ranges
    ranges = pins.cited_ranges(bib.body)
    if os.path.abspath(args.file) == os.path.abspath(pins.BODY):
        for extra in pins.ON_REQUEST:
            if os.path.isfile(extra):
                with open(extra) as f:
                    for eid, rs in pins.cited_ranges(f.read()).items():
                        ranges.setdefault(eid, set()).update(rs)
    tags = set()
    counts = collections.Counter()
    for eid, t in sorted(targets.items()):
        counts[t.kind] += 1
        if t.kind in ("git", "local"):
            if t.ref != t.sha:
                tags.add((t.repo, t.ref, t.sha))
            k = store.kind(t.repo, t.sha, t.path)
            if k == "unknown":
                warns.append("%s: not checked offline (%s@%s:%s)" % (eid, t.repo, pins.short(t.sha), t.path))
            elif k not in ("file", "dir"):
                fails.append("%s: %s@%s has no %s" % (eid, t.repo, pins.short(t.sha), t.path or "(root)"))
                continue
            if t.kind == "local":
                warns.append(
                    "%s: %s exists only as a local clone; the link does not resolve for others" % (eid, t.repo)
                )
            for r in sorted(ranges.get(eid, ())):
                hi = int(r.split("-")[-1])
                if k == "dir":
                    fails.append("%s:%s cites lines in a directory (%s)" % (eid, r, t.path))
                    continue
                n = store.lines(t.repo, t.sha, t.path)
                if n is None:
                    (warns if args.offline else fails).append(
                        "%s:%s: could not read %s@%s:%s" % (eid, r, t.repo, pins.short(t.sha), t.path)
                    )
                elif hi > n:
                    fails.append("%s:%s: %s has only %d lines at %s" % (eid, r, t.path, n, pins.short(t.sha)))
        elif t.kind == "compare":
            for sha in (t.note, t.sha):
                ok = store.commit_exists(t.repo, sha)
                if ok is False:
                    fails.append("%s: commit %s missing in %s" % (eid, pins.short(sha), t.repo))
            if eid in ranges:
                fails.append("%s cites line ranges in a pull request" % eid)
        elif t.kind == "gist":
            if args.web:
                ok, code = http_ok(t.url())
                if not ok:
                    fails.append("%s: gist revision %s answered %s" % (eid, t.url(), code))
        elif t.kind == "web":
            if not t.note:
                warns.append("%s: no archive.org snapshot for %s" % (eid, t.live))
            if args.web:
                ok, code = http_ok(t.live)
                if not ok:
                    warns.append("%s: live %s answered %s" % (eid, t.live, code))
                if t.note:
                    snap = "https://web.archive.org/web/%s/%s" % (t.note, t.live)
                    ok, code = http_ok(snap)
                    if not ok:
                        fails.append("%s: snapshot %s answered %s" % (eid, snap, code))
        elif t.kind == "live":
            warns.append("%s: live by nature (%s)" % (eid, t.tail))
        elif t.kind == "unpinned":
            warns.append("%s: not pinned (%s)" % (eid, t.tail))
        if t.kind not in ("git", "local") and eid in ranges:
            fails.append("%s cites line ranges but is not a pinned file" % eid)

    # 3. tags
    if not args.offline:
        for repo, tag, sha in sorted(tags):
            got = ls_remote_tag(repo, tag)
            if got != sha:
                fails.append(
                    "tag %s of %s points at %s, pins.py expects %s"
                    % (tag, repo, got and pins.short(got), pins.short(sha))
                )

    store.save()
    n_ranges = sum(len(v) for k, v in ranges.items() if k in targets)
    print(
        "checked %d entries (%s), %d cited ranges, %d tags; gh calls %d, HTTPS calls %d; %.0f s"
        % (
            len(targets),
            ", ".join("%s %d" % kv for kv in sorted(counts.items())),
            n_ranges,
            len(tags),
            store.gh_calls,
            store.http_calls,
            time.monotonic() - started,
        )
    )
    for w in warns:
        print("WARN", w)
    for f in fails:
        print("FAIL", f)
    print("OK" if not fails else "%d failures" % len(fails))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
