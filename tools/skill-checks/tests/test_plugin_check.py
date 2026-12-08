#!/usr/bin/env python3
"""Tests for tools/skill-checks/plugin_check.py.

    python3 tools/skill-checks/tests/test_plugin_check.py      # or: python3 -m unittest discover tools/skill-checks/tests

Each test writes a small made-up repository with two skills and distribution manifests into a temporary folder.
Standard library only.
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import plugin_check as pc  # noqa: E402

REPO = HERE.parents[2]


def skill_md(name: str, description: str = '"Use when testing."') -> str:
    return f"---\nname: {name}\ndescription: {description}\n---\n\n# {name}\n"


class PluginCheck(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp(prefix="plugin-check-"))
        self.write("skills/demo/SKILL.md", skill_md("demo"))
        self.write("skills/demo-maintainer/SKILL.md", skill_md("demo-maintainer"))
        self.manifest = {"name": "demo", "description": "Use when testing.", "version": "0.1.0"}
        self.market = {
            "name": "demo-skill",
            "owner": {"name": "Demo maintainers"},
            "plugins": [
                {"name": "demo", "description": "Use when testing.", "source": "./", "skills": ["./skills/demo"]}
            ],
        }
        self.save_market()
        for rel in pc.DISTRIBUTION_MANIFESTS:
            self.save_manifest(rel, self.manifest)

    def tearDown(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)

    def write(self, rel: str, text: str) -> None:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def save_market(self) -> None:
        self.write(".claude-plugin/marketplace.json", json.dumps(self.market))

    def save_manifest(self, rel: str, data: dict) -> None:
        if rel == pc.CLAUDE_PLUGIN:
            data = {"skills": ["./skills/demo"]} | data
        self.write(rel, json.dumps(data))

    def errors(self) -> list[str]:
        return pc.run(self.root)

    def assertOneError(self, needle: str) -> None:
        errs = self.errors()
        self.assertEqual(len(errs), 1, errs)
        self.assertIn(needle, errs[0])

    def test_clean_tree_passes(self) -> None:
        self.assertEqual(self.errors(), [])

    def test_this_repository_passes(self) -> None:
        self.assertEqual(pc.run(REPO), [])

    def test_name_must_match_folder(self) -> None:
        self.write("skills/demo-maintainer/SKILL.md", skill_md("demo-maint"))
        self.assertOneError("does not match its folder")

    def test_description_required(self) -> None:
        self.write("skills/demo-maintainer/SKILL.md", skill_md("demo-maintainer", '""'))
        self.assertOneError("no description")

    def test_description_limit(self) -> None:
        self.write("skills/demo/SKILL.md", skill_md("demo", "x" * 1025))
        self.assertTrue(any("skills/demo/SKILL.md: description is 1025 characters" in error for error in self.errors()))

    def test_unclosed_frontmatter(self) -> None:
        self.write("skills/demo-maintainer/SKILL.md", "---\nname: demo-maintainer\ndescription: x\n")
        self.assertOneError("not closed")

    def test_bad_double_quoted_value(self) -> None:
        self.write("skills/demo-maintainer/SKILL.md", skill_md("demo-maintainer", '"unterminated'))
        self.assertOneError("bad double-quoted string")

    def test_block_and_nested_values_parse(self) -> None:
        text = "---\nname: demo\ndescription: >\n  Use when\n  testing.\nmetadata:\n  local-path: x\n---\n"
        self.assertEqual(pc.parse_frontmatter(text)["description"], "Use when testing.")

    def test_missing_skill_folder(self) -> None:
        self.market["plugins"][0]["skills"] = ["./skills/nope"]
        self.save_market()
        self.save_manifest(pc.CLAUDE_PLUGIN, self.manifest | {"skills": ["./skills/nope"]})
        self.assertOneError("does not exist")

    def test_plugin_name_must_match_its_one_skill(self) -> None:
        self.market["plugins"][0]["name"] = "other"
        self.save_market()
        self.assertTrue(any("should have the same name" in error for error in self.errors()))

    def test_version_must_be_semver(self) -> None:
        self.save_manifest(pc.CLAUDE_PLUGIN, self.manifest | {"version": "v1"})
        self.assertOneError("not a semantic version")

    def test_claude_version_cannot_appear_in_both_places(self) -> None:
        self.market["plugins"][0]["version"] = "0.1.0"
        self.save_market()
        self.assertOneError("exactly one")

    def test_claude_version_can_appear_in_the_marketplace_only(self) -> None:
        self.market["plugins"][0]["version"] = "0.1.0"
        self.save_market()
        manifest = self.manifest.copy()
        del manifest["version"]
        self.save_manifest(pc.CLAUDE_PLUGIN, manifest)
        self.assertEqual(self.errors(), [])

    def test_claude_version_cannot_be_missing_from_both_places(self) -> None:
        manifest = self.manifest.copy()
        del manifest["version"]
        self.save_manifest(pc.CLAUDE_PLUGIN, manifest)
        self.assertOneError("exactly one")

    def test_other_manifest_versions_must_agree(self) -> None:
        for rel in pc.DISTRIBUTION_MANIFESTS[1:]:
            with self.subTest(manifest=rel):
                self.save_manifest(rel, self.manifest | {"version": "0.2.0"})
                self.assertOneError(f"{rel}: version '0.2.0' differs from the Claude version")
                self.save_manifest(rel, self.manifest)

    def test_manifest_name_and_description_must_agree(self) -> None:
        for rel in pc.DISTRIBUTION_MANIFESTS:
            for key in ("name", "description"):
                with self.subTest(manifest=rel, field=key):
                    self.save_manifest(rel, self.manifest | {key: "other"})
                    self.assertOneError(f"{rel}: {key} differs from the marketplace entry")
                    self.save_manifest(rel, self.manifest)

    def test_claude_skill_path_must_agree(self) -> None:
        self.write(pc.CLAUDE_PLUGIN, json.dumps(self.manifest))
        self.assertOneError("skills differ from the marketplace entry")

    def test_skill_description_can_differ_from_manifests_and_use_its_full_limit(self) -> None:
        self.write("skills/demo/SKILL.md", skill_md("demo", "x" * 1024))
        self.assertEqual(self.errors(), [])

    def test_agreeing_manifests_must_fit_the_short_description_limit(self) -> None:
        for length in (200, 201):
            with self.subTest(length=length):
                description = "x" * length
                self.market["plugins"][0]["description"] = description
                self.save_market()
                for rel in pc.DISTRIBUTION_MANIFESTS:
                    self.save_manifest(rel, self.manifest | {"description": description})
                if length == 200:
                    self.assertEqual(self.errors(), [])
                else:
                    self.assertOneError("the root plugin description exceeds claude.ai's 200-character limit")

    def test_manifest_is_required(self) -> None:
        rel = ".antigravity-plugin/plugin.json"
        (self.root / rel).unlink()
        self.assertOneError(f"{rel}: missing")

    def test_manifest_must_be_an_object(self) -> None:
        self.write("gemini-extension.json", "null")
        self.assertOneError("gemini-extension.json: the top level must be an object")

    def test_root_plugin_manifest_is_rejected(self) -> None:
        self.write("plugin.json", json.dumps(self.manifest))
        self.assertOneError("a root manifest would override the legacy Codex packaging")

    def test_release_manifest_must_agree_once_released(self) -> None:
        self.write(".release-please-manifest.json", "{}")
        self.assertEqual(self.errors(), [])
        self.write(".release-please-manifest.json", json.dumps({".": "0.2.0"}))
        self.assertOneError("released version")

    def test_broken_marketplace_json(self) -> None:
        self.write(".claude-plugin/marketplace.json", "{")
        self.assertOneError("does not parse as JSON")


if __name__ == "__main__":
    unittest.main()
