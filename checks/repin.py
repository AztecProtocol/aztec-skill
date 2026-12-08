#!/usr/bin/env python3
"""Re-pin the claim checks and rigs to another Aztec release tag. Standard library only (git only for --verify).

    python3 checks/repin.py --tag v6.1.0            # dry run: list every pin that would change, change nothing
    python3 checks/repin.py --tag v6.1.0 --write    # apply the changes
    python3 checks/repin.py --tag v6.1.0 --verify   # also ask each repository (git ls-remote) that the tag exists

What it changes
---------------
- Every Nargo.toml under checks/ (build output in target/ and node_modules/ is skipped; the fetched PrivateFPC
  copy in checks/claims/_vendor/ is included when present): a dependency whose `git` is one of the Aztec
  repositories in AZTEC_REPOS gets `tag = "<new tag>"`. Only the tag string changes; the rest of each line is kept.
- Every package.json under checks/, if any: a dependency named @aztec/... or @aztec-labs/... gets the tag's
  version without the "v" (any ^ or ~ prefix is kept). Today the JavaScript checks have no package.json: they
  import the packages that the installed `aztec` toolchain ships (see claims/_harness/run.sh), so for them the
  pin is the toolchain you install.

Pins on other repositories (noir-lang libraries, groth16-verifier) are listed as left unchanged: they follow
their own releases, and a migration may need to move them by hand. A tag that a repository does not have shows up
with --verify (aztec-standards, for example, may tag a release later than Aztec does).

Not changed, by design: version numbers written in comments and READMEs ("ran at v6.0.0") record what was run;
update them when you re-run a check. checks/claims/fetch-private-fee-juice.sh rewrites the fetched copy's pins to
v6.0.0 and checks SHA-256 sums of the result, so run it first and then this script, which re-pins the copy in
_vendor/; the script itself keeps describing the copy the checks first ran with.

Exit status: 0 on success (also when nothing needs changing), 1 if --verify finds a missing tag, 2 on bad input.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
# Repositories whose tags follow Aztec's release tags (vX.Y.Z), matched case-insensitively on owner/name.
AZTEC_REPOS = {
    "aztec-labs-eng/aztec-node",
    "aztec-labs-eng/aztec-nr",
    "aztecprotocol/aztec-packages",
    "aztecprotocol/aztec-nr",
    "aztecprotocol/aztec-standards",
}
TAG = re.compile(r"^v\d+\.\d+\.\d+(?:-[0-9A-Za-z.]+)?$")
SKIP_DIRS = {"target", "node_modules", ".git", "__pycache__"}
# One dependency line of a Nargo.toml: name = { ... git = "<url>" ... tag = "<tag>" ... } (keys in any order).
DEP = re.compile(r"^(\s*[A-Za-z0-9_-]+\s*=\s*\{)(.*)(\}\s*(?:#.*)?)$")
GIT = re.compile(r'\bgit\s*=\s*"([^"]+)"')
TAGVAL = re.compile(r'(\btag\s*=\s*")([^"]*)(")')
GITHUB = re.compile(r"^https?://github\.com/([^/]+/[^/]+?)(?:\.git)?/?$")
NPM_SCOPES = ("@aztec/", "@aztec-labs/")


def walk(root: Path, filename: str) -> list[Path]:
    found = []
    for path in sorted(root.rglob(filename)):
        if not SKIP_DIRS.intersection(path.relative_to(root).parts):
            found.append(path)
    return found


def repo_of(url: str) -> str | None:
    m = GITHUB.match(url)
    return m.group(1) if m else None


def plan_nargo(
    path: Path, tag: str
) -> tuple[str, list[tuple[int, str, str, str]], list[tuple[int, str, str]], set[str]]:
    """Return (new text, changes [(line, repo, old, new)], left [(line, repo or url, tag)], Aztec repos seen)."""
    changes, left, out, seen = [], [], [], set()
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(keepends=True), 1):
        m = DEP.match(line.rstrip("\r\n"))
        git = GIT.search(m.group(2)) if m else None
        tagm = TAGVAL.search(m.group(2)) if m else None
        if not (git and tagm):
            out.append(line)
            continue
        url, old = git.group(1), tagm.group(2)
        repo = repo_of(url)
        if repo and repo.lower() in AZTEC_REPOS:
            seen.add(repo)
            if old != tag:
                line = line.replace(tagm.group(0), f"{tagm.group(1)}{tag}{tagm.group(3)}", 1)
                changes.append((n, repo, old, tag))
        else:
            left.append((n, repo or url, old))
        out.append(line)
    return "".join(out), changes, left, seen


def plan_package(path: Path, tag: str) -> tuple[str, list[tuple[int, str, str, str]]]:
    """Return (new text, changes [(line, package, old, new)]) for @aztec/* and @aztec-labs/* dependencies."""
    version = tag[1:]
    text = path.read_text(encoding="utf-8")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise ValueError(f"{path}: not valid JSON ({e})") from None
    wanted = set()
    for section in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
        for name, spec in (data.get(section) or {}).items():
            if name.startswith(NPM_SCOPES) and isinstance(spec, str):
                wanted.add(name)
    changes, out = [], []
    for n, line in enumerate(text.splitlines(keepends=True), 1):
        m = re.match(r'^(\s*"([^"]+)"\s*:\s*")([~^]?)([^"]*)(".*)$', line, re.S)
        if m and m.group(2) in wanted and m.group(4) != version:
            changes.append((n, m.group(2), m.group(3) + m.group(4), m.group(3) + version))
            line = f"{m.group(1)}{m.group(3)}{version}{m.group(5)}"
        out.append(line)
    return "".join(out), changes


def tag_exists(repo: str, tag: str) -> bool:
    url = f"https://github.com/{repo}.git"
    res = subprocess.run(
        ["git", "ls-remote", "--tags", url, f"refs/tags/{tag}"], capture_output=True, text=True, timeout=60
    )
    return res.returncode == 0 and bool(res.stdout.strip())


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Re-pin the claim checks and rigs to another Aztec release tag.")
    ap.add_argument("--tag", required=True, help="Aztec release tag, such as v6.1.0")
    ap.add_argument("--write", action="store_true", help="apply the changes (default: dry run)")
    ap.add_argument("--verify", action="store_true", help="check with git ls-remote that each repository has the tag")
    ap.add_argument("--root", type=Path, default=HERE, help="folder to re-pin (default: checks/)")
    args = ap.parse_args(argv)
    if not TAG.match(args.tag):
        print(f"error: --tag must look like v6.1.0 (got {args.tag!r})", file=sys.stderr)
        return 2
    root = args.root.resolve()
    edits: list[tuple[Path, str]] = []
    repos: set[str] = set()
    total = 0
    left_all: list[str] = []
    try:
        for path in walk(root, "Nargo.toml"):
            text, changes, left, seen = plan_nargo(path, args.tag)
            repos |= seen
            rel = path.relative_to(root).as_posix()
            for n, repo, old, new in changes:
                print(f"{rel}:{n}: {repo} {old} -> {new}")
            for n, what, old in left:
                left_all.append(f"{rel}:{n}: {what} {old}")
            if changes:
                edits.append((path, text))
                total += len(changes)
        for path in walk(root, "package.json"):
            text, changes = plan_package(path, args.tag)
            rel = path.relative_to(root).as_posix()
            for n, name, old, new in changes:
                print(f"{rel}:{n}: {name} {old} -> {new}")
            if changes:
                edits.append((path, text))
                total += len(changes)
    except (OSError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    if left_all:
        print(f"\nleft unchanged (not an Aztec repository; move by hand if the migration needs it): {len(left_all)}")
        for item in left_all:
            print(f"  {item}")
    if args.write:
        for path, text in edits:
            path.write_text(text, encoding="utf-8")
        print(f"\n{total} pin(s) changed in {len(edits)} file(s).")
    else:
        print(f"\ndry run: {total} pin(s) in {len(edits)} file(s) would change; pass --write to apply.")
    missing = []
    if args.verify:
        for repo in sorted(repos):
            ok = tag_exists(repo, args.tag)
            print(f"verify: {repo} {args.tag}: {'found' if ok else 'MISSING'}")
            if not ok:
                missing.append(repo)
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
