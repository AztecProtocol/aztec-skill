#!/usr/bin/env python3
"""Check skill frontmatter and plugin packaging. Standard library only.

    python3 tools/skill-checks/plugin_check.py              # check this repository; exit 0 if all is well, else 1
    python3 tools/skill-checks/plugin_check.py --root DIR   # check another tree (the tests use it)

What it checks
--------------
1. Every skills/<folder>/SKILL.md starts with a frontmatter block ("---" lines) that parses as simple YAML
   key: value lines (plain, single-quoted or double-quoted values, or a "|" or ">" block), and has
   - a `name` equal to <folder>, made of lowercase letters, digits and single hyphens, at most 64 characters;
   - a non-empty `description` of at most 1,024 characters.
   These are the Agent Skills rules. Agents such as Claude Code and Codex use the SKILL.md description to
   decide when to load the skill.
2. .claude-plugin/marketplace.json parses and has a `name`, an `owner.name` and a non-empty `plugins` list. Each
   plugin entry has a `name`, a `source` and a `skills` list. Every listed skill folder
   exists, holds a SKILL.md that passed check 1, and lies inside the plugin's source. A plugin that lists exactly
   one skill must have that skill's name, so the plugin name, the skill folder and the marketplace entry agree.
3. The root plugin's Claude Code, Gemini CLI and Antigravity manifests are required. They share the marketplace
   entry's name and short description. The claude.ai ZIP uses that short description to fit the upload's
   200-character limit. Both Claude manifests select the same skill. The version is set in exactly one Claude
   manifest and matches Gemini CLI, Antigravity and the recorded release once release-please has shipped one.
   A root plugin.json would change how Codex loads the plugin.

The heavier validation (`claude plugin validate --strict .`) runs in CI as its own job; this check needs no
installs and runs in check-all.sh.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
NAME = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
SEMVER = re.compile(r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$")
KEY = re.compile(r"^([A-Za-z_][A-Za-z0-9_-]*):(?:\s+(.*))?$")
CLAUDE_PLUGIN = ".claude-plugin/plugin.json"
DISTRIBUTION_MANIFESTS = (CLAUDE_PLUGIN, "gemini-extension.json", ".antigravity-plugin/plugin.json")


def parse_frontmatter(text: str) -> dict[str, str]:
    """Parse the leading "---" block of a SKILL.md into top-level string values. Raise ValueError if malformed.

    Only the YAML a SKILL.md needs is understood: top-level `key: value` lines, where the value is plain,
    single-quoted, double-quoted (JSON-style escapes) or a "|" / ">" block of indented lines. Indented lines
    under a key with no value (a nested map such as `metadata:`) are skipped.
    """
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError("no frontmatter: the file must start with a '---' line")
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
    except StopIteration:
        raise ValueError("frontmatter is not closed by a second '---' line") from None
    out: dict[str, str] = {}
    i = 1
    while i < end:
        line = lines[i]
        if not line.strip() or line.lstrip().startswith("#") or line.startswith((" ", "\t")):
            i += 1
            continue
        m = KEY.match(line)
        if not m:
            raise ValueError(f"frontmatter line {i + 1} is not 'key: value': {line[:80]!r}")
        key, raw = m.group(1), (m.group(2) or "").strip()
        if key in out:
            raise ValueError(f"frontmatter key {key!r} appears twice")
        i += 1
        if raw[:1] in ("|", ">"):
            block = []
            while i < end and (not lines[i].strip() or lines[i].startswith((" ", "\t"))):
                block.append(lines[i].strip())
                i += 1
            out[key] = ("\n" if raw[0] == "|" else " ").join(block).strip()
        elif raw.startswith('"'):
            try:
                value, rest = json.JSONDecoder().raw_decode(raw)
            except json.JSONDecodeError as e:
                raise ValueError(f"frontmatter key {key!r}: bad double-quoted string ({e.msg})") from None
            if rest != len(raw) and raw[rest:].strip() and not raw[rest:].strip().startswith("#"):
                raise ValueError(f"frontmatter key {key!r}: text after the closing quote")
            out[key] = value
        elif raw.startswith("'"):
            if len(raw) < 2 or not raw.endswith("'"):
                raise ValueError(f"frontmatter key {key!r}: single-quoted string not closed on its line")
            out[key] = raw[1:-1].replace("''", "'")
        else:
            out[key] = raw
    return out


def check_skills(root: Path, errors: list[str]) -> dict[str, dict[str, str]]:
    """Check every skills/*/SKILL.md; return {folder: frontmatter} for the ones that passed."""
    good: dict[str, dict[str, str]] = {}
    folders = sorted(p for p in (root / "skills").glob("*/") if p.is_dir())
    if not folders:
        errors.append("no skill folders under skills/")
    for folder in folders:
        skill = folder / "SKILL.md"
        where = skill.relative_to(root).as_posix()
        if not skill.is_file():
            errors.append(f"{folder.relative_to(root).as_posix()}/: no SKILL.md")
            continue
        try:
            fm = parse_frontmatter(skill.read_text(encoding="utf-8"))
        except ValueError as e:
            errors.append(f"{where}: {e}")
            continue
        ok = True
        name = fm.get("name", "")
        if not name:
            errors.append(f"{where}: frontmatter has no name")
            ok = False
        elif name != folder.name:
            errors.append(f"{where}: name {name!r} does not match its folder {folder.name!r}")
            ok = False
        elif not NAME.match(name) or len(name) > 64:
            errors.append(f"{where}: name {name!r} must be lowercase letters, digits and single hyphens, <= 64 chars")
            ok = False
        desc = fm.get("description", "").strip()
        if not desc:
            errors.append(f"{where}: frontmatter has no description, or it is empty")
            ok = False
        elif len(desc) > 1024:
            errors.append(f"{where}: description is {len(desc)} characters; the limit is 1,024")
            ok = False
        if ok:
            good[folder.name] = fm
    return good


def load_json_object(path: Path, root: Path, errors: list[str]) -> dict | None:
    label = path.relative_to(root).as_posix()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        errors.append(f"{label}: does not parse as JSON ({e})")
        return None
    if not isinstance(data, dict):
        errors.append(f"{label}: the top level must be an object")
        return None
    return data


def check_marketplace(root: Path, skills: dict[str, dict[str, str]], errors: list[str]) -> list[dict]:
    path = root / ".claude-plugin" / "marketplace.json"
    if not path.is_file():
        errors.append(".claude-plugin/marketplace.json: missing")
        return []
    data = load_json_object(path, root, errors)
    if data is None:
        return []
    for key in ("name",):
        if not isinstance(data.get(key), str) or not data[key]:
            errors.append(f"marketplace.json: no {key}")
    if not isinstance(data.get("owner"), dict) or not data["owner"].get("name"):
        errors.append("marketplace.json: no owner.name")
    plugins = data.get("plugins")
    if not isinstance(plugins, list) or not plugins:
        errors.append("marketplace.json: plugins must be a non-empty list")
        return []
    for n, plugin in enumerate(plugins):
        label = f"marketplace.json plugins[{n}]"
        if not isinstance(plugin, dict):
            errors.append(f"{label}: not an object")
            continue
        pname = plugin.get("name")
        if not isinstance(pname, str) or not NAME.match(pname or ""):
            errors.append(f"{label}: name {pname!r} must be lowercase letters, digits and single hyphens")
        label = f"marketplace.json plugin {pname!r}"
        source = plugin.get("source")
        if not isinstance(source, str) or not source.startswith("./"):
            errors.append(f"{label}: source {source!r} must be a relative path starting './'")
            continue
        base = (root / source).resolve()
        listed = plugin.get("skills")
        if not isinstance(listed, list) or not listed:
            errors.append(f"{label}: skills must be a non-empty list of folders")
            continue
        names = []
        for entry in listed:
            folder = (root / entry).resolve() if isinstance(entry, str) else None
            if folder is None or not folder.is_dir():
                errors.append(f"{label}: skill folder {entry!r} does not exist")
                continue
            if base != folder and base not in folder.parents:
                errors.append(f"{label}: skill folder {entry!r} is outside the plugin source {source!r}")
            if folder.parent != (root / "skills").resolve() or folder.name not in skills:
                errors.append(f"{label}: skill folder {entry!r} is not a skills/<name>/ folder that passed its checks")
                continue
            names.append(skills[folder.name]["name"])
        if len(listed) == 1 and names and names[0] != pname:
            errors.append(f"{label}: lists the one skill {names[0]!r}; the plugin should have the same name")
    return plugins


def check_distribution(root: Path, entry: dict, errors: list[str]) -> None:
    description = entry.get("description")
    if not isinstance(description, str) or not description.strip():
        errors.append("marketplace.json: the root plugin must have a description")
    elif len(description) > 200:
        errors.append("marketplace.json: the root plugin description exceeds claude.ai's 200-character limit")

    if (root / "plugin.json").exists():
        errors.append("plugin.json: a root manifest would override the legacy Codex packaging")
    manifests = {}
    for rel in DISTRIBUTION_MANIFESTS:
        path = root / rel
        if not path.is_file():
            errors.append(f"{rel}: missing")
            continue
        data = load_json_object(path, root, errors)
        if data is None:
            continue
        manifests[rel] = data
        for key in ("name", "description"):
            if data.get(key) != entry.get(key):
                errors.append(f"{rel}: {key} differs from the marketplace entry")

    claude = manifests.get(CLAUDE_PLUGIN)
    if claude is None:
        return
    if claude.get("skills") != entry.get("skills"):
        errors.append(f"{CLAUDE_PLUGIN}: skills differ from the marketplace entry")
    if ("version" in claude) == ("version" in entry):
        errors.append(f"Claude version must appear in exactly one of {CLAUDE_PLUGIN} and marketplace.json")
        return
    version = claude.get("version", entry.get("version"))
    if not isinstance(version, str) or not SEMVER.fullmatch(version):
        errors.append(f"Claude version {version!r} is not a semantic version (X.Y.Z)")
        return
    for rel, data in manifests.items():
        if rel != CLAUDE_PLUGIN and data.get("version") != version:
            errors.append(f"{rel}: version {data.get('version')!r} differs from the Claude version {version!r}")

    release_path = root / ".release-please-manifest.json"
    if release_path.is_file():
        data = load_json_object(release_path, root, errors)
        if data is not None and "." in data and data["."] != version:
            errors.append(
                f".release-please-manifest.json: released version {data['.']!r} differs from the Claude version "
                f"{version!r} (release-please updates both)"
            )


def run(root: Path) -> list[str]:
    errors: list[str] = []
    skills = check_skills(root, errors)
    plugins = check_marketplace(root, skills, errors)
    if plugins and isinstance(plugins[0], dict):
        check_distribution(root, plugins[0], errors)
    return errors


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", type=Path, default=REPO, help="repository root to check (default: this repository)")
    args = ap.parse_args(argv)
    errors = run(args.root.resolve())
    for e in errors:
        print(f"error: {e}")
    if errors:
        print(f"{len(errors)} problem(s)")
        return 1
    print("ok: skill frontmatter and plugin packaging")
    return 0


if __name__ == "__main__":
    sys.exit(main())
