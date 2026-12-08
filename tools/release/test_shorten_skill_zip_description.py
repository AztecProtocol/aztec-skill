import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from shorten_skill_zip_description import SKILL_MEMBER

SCRIPT = Path(__file__).with_name("shorten_skill_zip_description.py")


class ShortenSkillZipDescription(unittest.TestCase):
    def setUp(self) -> None:
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        directory = Path(temp.name)
        self.archive = directory / "skill.zip"
        self.marketplace = directory / "marketplace.json"

    def write_marketplace(self, description: str) -> None:
        data = {
            "plugins": [
                {"name": "other", "description": "Another plugin."},
                {"name": "aztec-v6", "description": description},
            ]
        }
        self.marketplace.write_text(json.dumps(data), encoding="utf-8")

    def write_zip(self, skill: bytes) -> None:
        with ZipFile(self.archive, "w") as archive:
            archive.writestr(SKILL_MEMBER, skill)
            archive.writestr("aztec-v6/references/example.md", b"# Reference\n")
            archive.getinfo(SKILL_MEMBER).external_attr = 0

    def run_script(self) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, SCRIPT, self.archive, self.marketplace], capture_output=True, text=True, check=False
        )

    def test_replaces_only_the_frontmatter_description_line(self) -> None:
        header = b"---\r\nname: aztec-v6\r\n"
        body = b'\r\n---\r\n\r\n# Skill\n\ndescription: "Full description."'
        self.write_zip(header + b'description: "Full description."' + body)
        self.write_marketplace('Use for "Aztec" apps.')

        result = self.run_script()

        self.assertEqual(result.returncode, 0, result.stderr)
        with ZipFile(self.archive) as archive:
            self.assertEqual(archive.namelist(), [SKILL_MEMBER, "aztec-v6/references/example.md"])
            self.assertEqual(archive.read(SKILL_MEMBER), header + rb'description: "Use for \"Aztec\" apps."' + body)
            self.assertEqual(archive.getinfo(SKILL_MEMBER).external_attr, 0)
            self.assertEqual(archive.read("aztec-v6/references/example.md"), b"# Reference\n")

    def test_rejects_unexpected_frontmatter_and_leaves_archive_intact(self) -> None:
        self.write_marketplace("Short description.")
        for frontmatter in (
            b'---\nname: aztec-v6\ndescription: "Missing closing delimiter."\n',
            b"---\nname: aztec-v6\n---\n",
            b'---\nname: aztec-v6\ndescription: "First."\ndescription: "Second."\n---\n',
            b"---\nname: aztec-v6\ndescription: >\n  Folded description.\n---\n",
            b'---\nname: aztec-v6\ndescription: "Invalid \\q escape."\n---\n',
        ):
            with self.subTest(frontmatter=frontmatter):
                self.write_zip(frontmatter + b"\n# Skill\n")
                original = self.archive.read_bytes()

                result = self.run_script()

                self.assertEqual(result.returncode, 1)
                self.assertIn(f"error: {SKILL_MEMBER}:", result.stderr)
                self.assertEqual(self.archive.read_bytes(), original)

    def test_rejects_oversized_marketplace_description(self) -> None:
        self.write_zip(b'---\nname: aztec-v6\ndescription: "Full description."\n---\n')
        self.write_marketplace("x" * 201)
        original = self.archive.read_bytes()

        result = self.run_script()

        self.assertEqual(result.returncode, 1)
        self.assertIn("200 characters", result.stderr)
        self.assertEqual(self.archive.read_bytes(), original)
