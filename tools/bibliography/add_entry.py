#!/usr/bin/env python3
"""Add one entry to bibliography.md through the registry (stdlib only).

READ THIS FIRST (written for an AI maintainer)
------------------------------------------------
Never hand-edit bibliography.md to add an entry. A hand-added line has no
number in registry.json, so check_citations.py and check_pins.py fail and
repin.py refuses to run. This command
does the three writes together:

  1. registry.json   the key gets the group's next number (append-only:
                     numbers are never reused or renumbered);
  2. sentences.json  the sentence, keyed "<group>:<key>";
  3. bibliography.md re-rendered through pins.render_bibliography, so the
                     new line lands in path order with its pinned link.

Usage (from the repo root; dry run by default, --write to apply):

    python3 tools/bibliography/add_entry.py SOURCE "Sentence; open for ..."
    python3 tools/bibliography/add_entry.py --group N yarn-project/pxe/src/foo.ts "..."

SOURCE is a registry key (then --group is required) or a URL, from which the
group and key are worked out:
  github.com/AztecProtocol/aztec-packages/blob/v6.0.0/<path>    P  <path>
  github.com/AztecProtocol/aztec-packages/blob/<DOCS_SHA>/docs/developer_versioned_docs/version-v6.0.0/<route>.md
  docs.aztec.network/developers/<route>                          D  <route>
  github.com/aztec-labs-eng/aztec-node/blob/v6.1.0/<path>        N  <path>
  github.com/aztec-labs-eng/aztec-node/blob/v6.0.0/<path>        N  v6.0.0:<path>
  github.com/noir-lang/noir/blob/<tag>/docs/versioned_docs/version-<v>/<route>.md
                                                                 R  docs/<route>
  github.com/<org>/<repo>/blob|tree/<ref>/<path>                 E  <org>/<repo>:<path>
  forum.aztec.network/<rest>                                     F  <rest>
  any other http(s) URL                                          W  the URL without its scheme
The entry is always pinned where pins.py says (the group pin, or the repo's
pin in E_PINS), whatever ref the URL names; a different ref is reported, so
check that the cited text is at the pin. A source pins.py cannot pin stops the
run with pins.py's message: a new E repo needs a line in pins.E_PINS, and a
new F or W page needs its archive.org lookup in pins.WEB_SNAPSHOTS first.

The sentence: one short sentence saying what the source holds and when to
open it ("...; open for ..."), never a summary (see sentences.json's
_comment). Nothing is appended to it: flags such as "(has v6 errors: see
§22.2)" or a confidence note are written into the sentence by hand when they
apply. (The original converter's automatic flags are not applied here.)

It refuses to run when bibliography.md already differs from what pins.py
renders (a hand edit or a stale pin): fix that first (check_pins.py, then
repin.py), so this command's only change is the new line.
Afterwards cite the printed marker, e.g. [N149] or [N149:10-20], and run
check_citations.py and check_pins.py.
"""

import argparse
import json
import os
import re
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pins  # noqa: E402

SENTENCES = os.path.join(pins.HERE, "sentences.json")
GROUP_IDS = [g for g, _ in pins.GROUPS]


def strip_ext(route):
    route = re.sub(r"\.mdx?$", "", route)
    return re.sub(r"(^|/)index$", "", route)


def from_url(url):
    """URL -> (group, key, ref or None). Raises SystemExit when the URL is not understood."""
    u = urllib.parse.urlsplit(url if "://" in url else "https://" + url)
    host, path = u.netloc.lower(), u.path
    if host in ("docs.aztec.network", "www.docs.aztec.network"):
        p = path.strip("/")
        if p.startswith("developers"):
            return "D", strip_ext(p[len("developers") :].strip("/")), None
        return "D", "/" + strip_ext(p), None
    if host == "github.com":
        parts = path.strip("/").split("/")
        if len(parts) < 2:
            sys.exit("refusing: %s names no repo" % url)
        repo = "/".join(parts[:2])
        ref, rel = None, ""
        if len(parts) >= 4 and parts[2] in ("blob", "tree"):
            ref, rel = parts[3], "/".join(parts[4:])
        elif len(parts) > 2:
            sys.exit("refusing: %s is not a blob/ or tree/ link; give the file link or the key with --group" % url)
        if repo == pins.AP:
            if ref in (pins.DOCS_SHA, pins.DOCS_SHA[:10]) and rel.startswith(pins.DOCS_VERSION_DIR):
                return "D", strip_ext(rel[len(pins.DOCS_VERSION_DIR) :]), ref
            return "P", rel, ref
        if repo == pins.NODE:
            if ref in (pins.NODE_V600_TAG, pins.NODE_V600_SHA):
                return "N", "v6.0.0:" + rel, ref
            return "N", rel, ref
        if repo == pins.NOIR:
            m = re.match(r"docs/versioned_docs/version-[^/]+/(.*)$", rel)
            if not m:
                sys.exit("refusing: only Noir docs pages are R entries; %s is not under docs/versioned_docs/" % url)
            return "R", "docs/" + strip_ext(m.group(1)) if m.group(1) else "docs", ref
        return "E", "%s:%s" % (repo, rel), ref
    if host == "forum.aztec.network":
        return "F", path.strip("/"), None
    rest = (u.netloc + u.path).rstrip("/")
    return "W", rest + ("?" + u.query if u.query else ""), None


def expected_refs(group, key):
    """The refs a URL may name and still mean the pinned file (for the warning only)."""
    if group == "P":
        return {pins.PKGS_TAG, pins.PKGS_SHA}
    if group == "D":
        return {pins.DOCS_SHA, pins.DOCS_SHA[:10]}
    if group == "N":
        if key.startswith("v6.0.0:"):
            return {pins.NODE_V600_TAG, pins.NODE_V600_SHA}
        return {pins.NODE_TAG, pins.NODE_SHA}
    if group == "R":
        return {pins.NOIR_TAG, pins.NOIR_SHA}
    if group == "E":
        pin = pins.E_PINS.get(pins.e_repo(key))
        return set(pin[:2]) if pin else set()
    return set()


def current_entries(store):
    """bibliography.md's entries, pinned; refuses unless it renders unchanged."""
    bib = pins.load_bibliography(open(pins.BODY).read())
    if bib.inline:
        sys.exit("refusing: full-skill.md still has an inline Appendix B")
    parsed, unknown = pins.parse_appendix(bib.lines)
    if unknown:
        sys.exit(
            "refusing: bibliography.md has lines the renderer does not own (hand edits?):\n  " + "\n  ".join(unknown)
        )
    entries, _, errors = pins.pinned_entries(store, parsed, pins.registry_by_id())
    if errors:
        sys.exit(
            "refusing: bibliography.md has entries that cannot be pinned or are not registered:\n  "
            + "\n  ".join(errors)
        )
    cur = list(bib.lines)
    while cur and cur[-1] == "":
        cur.pop()
    if pins.render_bibliography(entries) != cur:
        sys.exit("refusing: bibliography.md differs from what pins.py renders; run check_pins.py and repin.py first")
    return entries


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("source", help="registry key (with --group) or URL")
    ap.add_argument("sentence", help="one short sentence: what the source holds; open for ...")
    ap.add_argument("--group", choices=GROUP_IDS, help="required when SOURCE is a key; checked when it is a URL")
    ap.add_argument("--write", action="store_true", help="write registry.json, sentences.json and bibliography.md")
    ap.add_argument("--offline", action="store_true", help="no gh calls; local clones only")
    args = ap.parse_args()

    looks_like_url = args.source.startswith(("http://", "https://")) or (
        not args.group and re.match(r"^[\w.-]+\.[a-z]{2,}/", args.source) is not None
    )
    if looks_like_url:
        group, key, ref = from_url(args.source)
        if args.group and args.group != group:
            sys.exit("refusing: %s is a %s source, not %s" % (args.source, group, args.group))
    else:
        if not args.group:
            sys.exit("refusing: SOURCE is not a URL, so --group is required")
        group, key, ref = args.group, args.source, None

    sentence = " ".join(args.sentence.split())
    if not sentence:
        sys.exit("refusing: empty sentence")
    rest = sentence.rstrip(".") + "."

    registry = json.load(open(pins.REGISTRY))
    registry.setdefault(group, {"keys": {}, "next": 1})
    if key in registry[group]["keys"]:
        sys.exit(
            "already registered: %s%d is %s %r; cite [%s%d]"
            % (group, registry[group]["keys"][key], group, key, group, registry[group]["keys"][key])
        )

    store = pins.Store(offline=args.offline)
    entries = current_entries(store)
    try:
        target = pins.resolve(store, group, key)
    except pins.PinError as x:
        store.save()
        sys.exit("refusing: %s" % x)
    if target.kind in ("git", "local") and target.path:
        k = store.kind(target.repo, target.sha, target.path)
        if k == "unknown":
            print("note: not checked offline: %s@%s:%s" % (target.repo, pins.short(target.sha), target.path))
        elif k not in ("file", "dir"):
            store.save()
            sys.exit("refusing: %s@%s has no %s" % (target.repo, pins.short(target.sha), target.path))
    if ref and ref not in expected_refs(group, key):
        print(
            "note: the URL names ref %s, but the entry is pinned at %s; check the cited text is there"
            % (ref, target.ref or target.sha)
        )

    num = registry[group]["next"]
    eid = "%s%d" % (group, num)
    new = {
        "id": eid,
        "group": group,
        "tail": target.tail,
        "rest": rest,
        "repo": pins.e_repo(key) if group == "E" else None,
        "target": target,
    }
    line = pins.entry_line(eid, target.tail, rest, target)
    lines = pins.render_bibliography(entries + [new])
    store.save()

    print("key:   %s %r" % (group, key))
    print("entry: %s" % line)
    at = lines.index(line)
    print("after: %s" % (lines[at - 1] or "(blank line)")[:160])
    if not args.write:
        print("dry run: nothing written; add --write to apply")
        return

    registry[group]["keys"][key] = num
    registry[group]["next"] = num + 1
    sentences = json.load(open(SENTENCES))
    sentences["%s:%s" % (group, key)] = rest
    with open(pins.REGISTRY, "w") as f:
        f.write(json.dumps(registry, indent=1, sort_keys=True))
    with open(SENTENCES, "w") as f:
        f.write(json.dumps(sentences, indent=1, ensure_ascii=False))
    with open(pins.BIBLIOGRAPHY, "w") as f:
        f.write("\n".join(lines) + "\n")
    print("wrote registry.json, sentences.json and bibliography.md; cite [%s]" % eid)
    print("next: python3 tools/bibliography/check_citations.py && python3 tools/bibliography/check_pins.py")


if __name__ == "__main__":
    main()
