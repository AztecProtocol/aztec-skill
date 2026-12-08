#!/usr/bin/env python3
"""Tests for checks/repin.py.

    python3 checks/tests/test_repin.py      # or: python3 -m unittest discover checks/tests

Each test writes a few made-up Nargo.toml and package.json files into a temporary folder and runs the script on
it with --root. No network: --verify is not exercised. Standard library only.
"""

from __future__ import annotations

import io
import json
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import repin  # noqa: E402

NARGO = """[package]
name = "probe"
type = "contract"

[dependencies]
aztec = { git = "https://github.com/aztec-labs-eng/aztec-node", tag = "v6.0.0", directory = "noir-projects/aztec-nr/aztec" }
token = { git = "https://github.com/AztecProtocol/aztec-standards", tag = "v6.0.0", directory = "src/token_contract" }
keccak256 = { tag = "v0.1.3", git = "https://github.com/noir-lang/keccak256" }
"""
PACKAGE = {"name": "probe", "dependencies": {"@aztec/aztec.js": "^6.0.0", "left-pad": "1.3.0"}}


class Repin(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp(prefix="repin-"))
        self.write("claims/B1/contract/Nargo.toml", NARGO)
        self.write("claims/B1/contract/target/dep/Nargo.toml", NARGO)  # build output: must be skipped
        self.write("rigs/r/package.json", json.dumps(PACKAGE, indent=2) + "\n")

    def tearDown(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)

    def write(self, rel: str, text: str) -> None:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def read(self, rel: str) -> str:
        return (self.root / rel).read_text(encoding="utf-8")

    def run_repin(self, *args: str) -> tuple[int, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = repin.main(["--root", str(self.root), *args])
        return code, out.getvalue() + err.getvalue()

    def test_dry_run_changes_nothing(self) -> None:
        before = self.read("claims/B1/contract/Nargo.toml")
        code, out = self.run_repin("--tag", "v6.1.0")
        self.assertEqual(code, 0)
        self.assertIn("3 pin(s) in 2 file(s) would change", out)
        self.assertEqual(self.read("claims/B1/contract/Nargo.toml"), before)

    def test_write_repins_aztec_repositories_only(self) -> None:
        code, out = self.run_repin("--tag", "v6.1.0", "--write")
        self.assertEqual(code, 0, out)
        expected = NARGO.replace('tag = "v6.0.0"', 'tag = "v6.1.0"')
        self.assertEqual(self.read("claims/B1/contract/Nargo.toml"), expected)
        self.assertIn('tag = "v0.1.3"', self.read("claims/B1/contract/Nargo.toml"))
        self.assertIn("noir-lang/keccak256 v0.1.3", out)  # listed as left unchanged
        self.assertEqual(self.read("claims/B1/contract/target/dep/Nargo.toml"), NARGO)
        pkg = json.loads(self.read("rigs/r/package.json"))
        self.assertEqual(pkg["dependencies"], {"@aztec/aztec.js": "^6.1.0", "left-pad": "1.3.0"})

    def test_second_run_is_a_no_op(self) -> None:
        self.run_repin("--tag", "v6.1.0", "--write")
        code, out = self.run_repin("--tag", "v6.1.0")
        self.assertEqual(code, 0)
        self.assertIn("0 pin(s) in 0 file(s) would change", out)

    def test_prerelease_tag_accepted(self) -> None:
        code, _ = self.run_repin("--tag", "v6.2.0-rc.1", "--write")
        self.assertEqual(code, 0)
        self.assertIn('tag = "v6.2.0-rc.1"', self.read("claims/B1/contract/Nargo.toml"))
        self.assertIn('"^6.2.0-rc.1"', self.read("rigs/r/package.json"))

    def test_bad_tag_rejected(self) -> None:
        for bad in ("6.1.0", "v6.1", "main"):
            code, out = self.run_repin("--tag", bad, "--write")
            self.assertEqual(code, 2, bad)
            self.assertIn("--tag must look like", out)
        self.assertEqual(self.read("claims/B1/contract/Nargo.toml"), NARGO)

    def test_real_checks_tree_parses(self) -> None:
        # The shipped checks: a dry run must find pins and change nothing.
        out = io.StringIO()
        with redirect_stdout(out):
            code = repin.main(["--tag", "v6.0.0"])
        self.assertEqual(code, 0)
        self.assertIn("would change", out.getvalue())


if __name__ == "__main__":
    unittest.main()
