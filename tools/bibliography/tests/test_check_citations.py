#!/usr/bin/env python3
"""Tests for tools/bibliography/check_citations.py.

    python3 tools/bibliography/tests/test_check_citations.py      # or: python3 -m unittest discover tools/bibliography/tests

Each test writes a small made-up body, bibliography and registry into a temporary folder, breaks one thing, and
checks that exactly that problem is reported. Standard library only.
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
import check_citations as cc  # noqa: E402

BODY = """# Skill

## 1. Start

### 1.1 First

- A fact [N1:10-20], another [E2] and a web page [W3]; see §1.2.

### 1.2 Second

- Two sources at once [N1:5; E2:7].
"""
BIB = """# Bibliography

### N. aztec-node
- N1  [yarn-project/a.ts](https://github.com/aztec-labs-eng/aztec-node/blob/v6.1.0/yarn-project/a.ts): A file; see §1.1.

### E. Ecosystem
- E2  [src/b.nr](https://github.com/someone/repo/blob/0123456789abcdef0123456789abcdef01234567/src/b.nr): Another file.

### W. Web
- W3  [example.org/page](https://example.org/page) ([snapshot 20261204120601](https://web.archive.org/web/20261204120601/https://example.org/page)): A page.
"""
REGISTRY = {
    "N": {"keys": {"v6.1.0:yarn-project/a.ts": 1}, "next": 2},
    "E": {"keys": {"someone/repo:src/b.nr": 2}, "next": 3},
    "W": {"keys": {"example.org/page": 3}, "next": 4},
}


class CheckCitations(unittest.TestCase):
    def setUp(self) -> None:
        self.dir = Path(tempfile.mkdtemp(prefix="check-citations-"))
        self.body, self.bib, self.reg = BODY, BIB, json.loads(json.dumps(REGISTRY))

    def tearDown(self) -> None:
        shutil.rmtree(self.dir, ignore_errors=True)

    def problems(self) -> list[str]:
        paths = {"body.md": self.body, "bibliography.md": self.bib, "registry.json": json.dumps(self.reg)}
        for name, text in paths.items():
            (self.dir / name).write_text(text, encoding="utf-8")
        return cc.check(self.dir / "body.md", self.dir / "bibliography.md", self.dir / "registry.json")

    def assertOne(self, needle: str) -> None:
        found = self.problems()
        self.assertEqual(len(found), 1, found)
        self.assertIn(needle, found[0])

    def test_clean(self) -> None:
        self.assertEqual(self.problems(), [])

    def test_repository_passes(self) -> None:
        extras = tuple(p for p in cc.ON_REQUEST if p.is_file())
        self.assertEqual(cc.check(cc.BODY, cc.BIB, cc.REGISTRY, extras), [])

    def test_cited_without_entry(self) -> None:
        self.body = self.body.replace("[E2]", "[E2] and [P9]")
        self.assertOne("[P9] is cited but has no entry")

    def test_entry_never_cited(self) -> None:
        self.body = self.body.replace(" and a web page [W3]", "")
        self.assertOne("W3 is never cited")

    def test_range_order(self) -> None:
        self.body = self.body.replace("[N1:10-20]", "[N1:20-10]")
        self.assertOne("line range")

    def test_range_zero(self) -> None:
        self.body = self.body.replace("[N1:10-20]", "[N1:0-3]")
        self.assertOne("line range")

    def test_marker_typo(self) -> None:
        self.body = self.body.replace("[N1:5; E2:7]", "[N1:5;E2:7]")
        self.assertOne("does not parse")

    def test_branch_pin(self) -> None:
        self.bib = self.bib.replace("/blob/v6.1.0/", "/blob/main/")
        self.assertOne("not a tag or commit")

    def test_unparsable_entry(self) -> None:
        self.bib = self.bib.replace("- E2  [src/b.nr]", "- E2 [src/b.nr]")
        self.assertOne("does not parse")

    def test_duplicate_entry(self) -> None:
        self.bib += "- E2  [src/c.nr](https://github.com/someone/repo/blob/v1.0.0/src/c.nr): Again.\n"
        self.assertOne("appears twice")

    def test_number_not_in_registry(self) -> None:
        self.reg["E"]["keys"] = {}
        self.assertOne("E2 has no number in registry.json")

    def test_web_page_without_snapshot(self) -> None:
        self.bib = self.bib.replace(
            " ([snapshot 20261204120601](https://web.archive.org/web/20261204120601/https://example.org/page))", ""
        )
        self.assertOne("needs a snapshot link")

    def test_web_page_marked_no_snapshot(self) -> None:
        self.bib = self.bib.replace(
            "([snapshot 20261204120601](https://web.archive.org/web/20261204120601/https://example.org/page))",
            "(no snapshot)",
        )
        self.assertEqual(self.problems(), [])

    def test_bad_section_reference(self) -> None:
        self.body = self.body.replace("see §1.2", "see §1.9")
        self.assertOne("§1.9 matches no heading")

    def test_on_request_file_is_checked_with_the_body(self) -> None:
        # A citation only in an on-request file still counts, and its § references must exist.
        self.body = self.body.replace(" and a web page [W3]", "")
        self.problems()  # writes the files
        extra = self.dir / "on-request.md"
        extra.write_text("A web page [W3]; see §1.9.\n", encoding="utf-8")
        found = cc.check(self.dir / "body.md", self.dir / "bibliography.md", self.dir / "registry.json", (extra,))
        self.assertEqual(found, ["on-request.md: §1.9 matches no heading in full-skill.md"], found)

    def test_citation_in_code_block_does_not_count(self) -> None:
        self.body = self.body.replace(" and a web page [W3]", "") + "\n```\n[W3]\n```\n"
        self.assertOne("W3 is never cited")


if __name__ == "__main__":
    unittest.main()
