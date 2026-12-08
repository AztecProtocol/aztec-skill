#!/usr/bin/env python3
"""Tests for tools/skill-checks/moved_not_lost.py.

    python3 tools/skill-checks/tests/test_moved_not_lost.py      # or: python3 -m unittest discover tools/skill-checks/tests

Each test builds a scratch git repository holding a copy of the working tree skill, makes
one commit there, and runs the check against it with --repo. Nothing in the real repository is changed.
Standard library only.
"""

from __future__ import annotations

import io
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import moved_not_lost as mnl  # noqa: E402

REPO = HERE.parents[2]
BODY = "skills/aztec-v6/references/full-skill.md"
PLANTED = (
    "The frobnication window of the zorblax relay is thirty-seven blocks, "
    "after which a pending claim is refunded to its sender."
)


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


class MovedNotLost(unittest.TestCase):
    def setUp(self) -> None:
        self.dir = Path(tempfile.mkdtemp(prefix="moved-not-lost-"))
        for scope in ("skills/aztec-v6", "skills/aztec-v6-maintainer"):
            shutil.copytree(REPO / scope, self.dir / scope, ignore=shutil.ignore_patterns("__pycache__"))
        git(self.dir, "init", "-q")
        git(self.dir, "config", "user.email", "test@example.invalid")
        git(self.dir, "config", "user.name", "test")
        # Plant a made-up fact, as its own bullet, so the base commit holds a sentence found nowhere else.
        body = self.body().splitlines(keepends=True)
        at = next(i for i, ln in enumerate(body) if ln.startswith("## ") and i > 50)
        body.insert(at, f"- {PLANTED}\n\n")
        (self.dir / BODY).write_text("".join(body), encoding="utf-8")
        self.commit("base: a scratch copy of the skill at HEAD, plus one planted fact")

    def tearDown(self) -> None:
        shutil.rmtree(self.dir, ignore_errors=True)

    def body(self) -> str:
        return (self.dir / BODY).read_text(encoding="utf-8")

    def commit(self, msg: str) -> None:
        git(self.dir, "add", "-A")
        git(self.dir, "commit", "-q", "-m", msg)

    def run_check(self, *extra: str) -> tuple[int, str]:
        out = io.StringIO()
        with redirect_stdout(out):
            code = mnl.main(["--repo", str(self.dir), *extra])
        return code, out.getvalue()

    def delete_planted(self) -> int:
        lines = self.body().splitlines(keepends=True)
        idx = next(i for i, ln in enumerate(lines) if PLANTED in ln)
        del lines[idx]
        (self.dir / BODY).write_text("".join(lines), encoding="utf-8")
        return idx + 1

    def test_planted_deletion_is_caught(self) -> None:
        line = self.delete_planted()
        self.commit("drop the planted fact")
        code, out = self.run_check()
        self.assertEqual(code, 1, out)
        self.assertIn(f"UNACCOUNTED {BODY}:{line}", out)
        self.assertIn("zorblax", out)

    def test_warn_exits_zero(self) -> None:
        self.delete_planted()
        self.commit("drop the planted fact")
        code, out = self.run_check("--warn")
        self.assertEqual(code, 0)
        self.assertIn("1 unaccounted", out)

    def test_real_identifier_deletion_is_caught(self) -> None:
        """Delete a real bullet whose code span appears nowhere else in the skill."""
        text = self.body()
        counts: dict[str, int] = {}
        for span in re.findall(r"`[A-Za-z_][A-Za-z0-9_]{5,}`", text):
            counts[span] = counts.get(span, 0) + 1
        lines = text.splitlines(keepends=True)
        idx = next(
            i
            for i, ln in enumerate(lines)
            if ln.startswith("- ")
            and len(ln.split()) >= 12
            and "GraphNode" not in ln
            and any(counts.get(s) == 1 for s in re.findall(r"`[A-Za-z_][A-Za-z0-9_]{5,}`", ln))
        )
        removed = lines.pop(idx)
        (self.dir / BODY).write_text("".join(lines), encoding="utf-8")
        self.commit("drop a real bullet")
        code, out = self.run_check()
        self.assertEqual(code, 1, f"deleting line {idx + 1} ({removed.strip()[:100]}) was not caught:\n{out}")
        self.assertIn(f"UNACCOUNTED {BODY}:{idx + 1}", out)

    def test_moved_and_reworded_passes(self) -> None:
        self.delete_planted()
        glossary = self.dir / "skills/aztec-v6/SKILL.md"
        reworded = PLANTED.replace("thirty-seven blocks", "thirty-seven blocks long").replace(
            "is refunded", "gets refunded"
        )
        glossary.write_text(glossary.read_text(encoding="utf-8") + f"\n- {reworded}\n", encoding="utf-8")
        self.commit("move the planted fact to SKILL.md, reworded")
        code, out = self.run_check("--all")
        self.assertEqual(code, 0, out)
        self.assertIn("moved (similar", out)
        self.assertIn("skills/aztec-v6/SKILL.md:", out)

    def test_cut_listed_by_quote_passes(self) -> None:
        self.delete_planted()
        notes = self.dir / "notes/PASS-NOTES.md"
        notes.parent.mkdir(parents=True)
        notes.write_text(
            '# Pass notes\n\n## Deliberate cuts\n\n- "frobnication window of the zorblax relay" '
            "(made up for the test)\n\n## Other\n\n- not a cut\n",
            encoding="utf-8",
        )
        self.commit("drop the planted fact, listed as a cut")
        code, out = self.run_check()
        self.assertEqual(code, 0, out)
        self.assertIn("1 listed as deliberate cuts", out)

    def test_cut_listed_by_line_passes(self) -> None:
        line = self.delete_planted()
        notes = self.dir / "NOTES.md"
        notes.write_text(f"### Deliberate cuts\n- full-skill.md:{line} (made up for the test)\n", encoding="utf-8")
        self.commit("drop the planted fact, listed by line")
        code, out = self.run_check()
        self.assertEqual(code, 0, out)

    def test_listed_rename_passes(self) -> None:
        lines = self.body().splitlines(keepends=True)
        idx = next(i for i, ln in enumerate(lines) if PLANTED in ln)
        lines[idx] = lines[idx].replace("zorblax relay", "`ZorblaxRelay`")
        (self.dir / BODY).write_text("".join(lines), encoding="utf-8")
        self.commit("name the relay by its identifier")
        lines[idx] = lines[idx].replace("`ZorblaxRelay`", "`QuuxRelay`")
        (self.dir / BODY).write_text("".join(lines), encoding="utf-8")
        self.commit("rename it, unlisted")
        code, out = self.run_check()
        self.assertEqual(code, 1, out)
        self.assertIn("identifier no longer in the skill: `ZorblaxRelay`", out)
        (self.dir / "NOTES.md").write_text(
            "## Deliberate cuts\n\n- rename `ZorblaxRelay` to `QuuxRelay`\n", encoding="utf-8"
        )
        git(self.dir, "add", "-A")
        git(self.dir, "commit", "-q", "--amend", "-m", "rename it, listed")
        code, out = self.run_check()
        self.assertEqual(code, 0, out)

    def test_cut_list_in_unchanged_file_is_ignored(self) -> None:
        """A cuts list counts only in a file the change adds or modifies."""
        notes = self.dir / "NOTES.md"
        notes.write_text('## Deliberate cuts\n- "frobnication window of the zorblax relay"\n', encoding="utf-8")
        self.commit("an old notes file")
        self.delete_planted()
        self.commit("drop the planted fact")
        code, out = self.run_check()
        self.assertEqual(code, 1, out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
