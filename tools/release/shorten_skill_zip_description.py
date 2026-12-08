#!/usr/bin/env python3
"""Replace the description in the release ZIP's SKILL.md for claude.ai."""

import argparse
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile

SKILL_NAME = "aztec-v6"
SKILL_MEMBER = f"{SKILL_NAME}/SKILL.md"
FRONTMATTER = re.compile(rb'\A---\r?\nname: aztec-v6\r?\ndescription: ("[^\r\n]*")\r?\n---(?:\r?\n|\Z)')


def marketplace_description(path: Path) -> str:
    data = json.loads(path.read_text(encoding="utf-8"))
    plugins = data.get("plugins") if isinstance(data, dict) else None
    if not isinstance(plugins, list):
        raise ValueError(f"{path}: expected a plugins list")
    entries = [entry for entry in plugins if isinstance(entry, dict) and entry.get("name") == SKILL_NAME]
    if len(entries) != 1:
        raise ValueError(f"{path}: expected exactly one {SKILL_NAME} entry")
    description = entries[0].get("description")
    if not isinstance(description, str) or not description.strip() or len(description) > 200:
        raise ValueError(f"{path}: {SKILL_NAME} requires a non-empty description of at most 200 characters")
    return description


def shorten_zip(archive: Path, marketplace: Path) -> None:
    description = marketplace_description(marketplace)
    with TemporaryDirectory(dir=archive.parent) as directory:
        updated = Path(directory) / archive.name
        with ZipFile(archive) as source:
            if source.namelist().count(SKILL_MEMBER) != 1:
                raise ValueError(f"{archive}: expected exactly one {SKILL_MEMBER}")
            skill = source.read(SKILL_MEMBER)
            match = FRONTMATTER.match(skill)
            if match is None:
                raise ValueError(f'{SKILL_MEMBER}: expected "---", name, double-quoted description, and "---"')
            try:
                original = json.loads(match[1])
            except ValueError:
                raise ValueError(f"{SKILL_MEMBER}: invalid double-quoted description") from None
            if not original.strip():
                raise ValueError(f"{SKILL_MEMBER}: empty description")
            start, end = match.span(1)
            skill = skill[:start] + json.dumps(description, ensure_ascii=False).encode("utf-8") + skill[end:]
            with ZipFile(updated, "w") as target:
                target.comment = source.comment
                for member in source.infolist():
                    attributes = member.external_attr
                    target.writestr(member, skill if member.filename == SKILL_MEMBER else source.read(member))
                    # zipfile supplies default permissions when git archive left the attributes unset.
                    member.external_attr = attributes
        updated.replace(archive)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("marketplace", type=Path)
    args = parser.parse_args()
    try:
        shorten_zip(args.archive, args.marketplace)
    except (OSError, ValueError, BadZipFile) as error:
        parser.exit(1, f"error: {error}\n")


if __name__ == "__main__":
    main()
