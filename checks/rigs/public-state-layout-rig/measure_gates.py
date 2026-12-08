#!/usr/bin/env python3
"""
measure_gates.py -- UltraHonk gate counts for the private-side operations the layout model
prices: a Poseidon2 hash of N fields, a 40-level merkle membership path, and re-deriving a
contract address from its preimage (what `get_contract_instance` costs in a private function).

This is how the PRIVATE_* constants in public_state_layout.py were obtained.  Re-run with:

    python3 measure_gates.py --nargo ~/.nargo/bin/nargo --bb <path to bb> \
        --protocol-types <path to noir-protocol-circuits/crates/types> --out gates.json

Each program is a small constrained Noir binary depending on `protocol_types`, compiled with
nargo and counted with `bb gates`.  The baseline program (`x*x == y`) is subtracted so the
numbers are the marginal cost of the operation.  Gate counts are backend-version dependent;
use them as ratios between options, not as absolute proving-time predictions.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

PROGRAMS = {
    "baseline": """
fn main(x: Field, y: pub Field) { assert(x * x == y); }
""",
    "hash1": """
use protocol_types::hash::poseidon2_hash;
fn main(x: [Field; 1], y: pub Field) { assert(poseidon2_hash(x) == y); }
""",
    "hash2": """
use protocol_types::hash::poseidon2_hash;
fn main(x: [Field; 2], y: pub Field) { assert(poseidon2_hash(x) == y); }
""",
    "hash3": """
use protocol_types::hash::poseidon2_hash;
fn main(x: [Field; 3], y: pub Field) { assert(poseidon2_hash(x) == y); }
""",
    "hash4": """
use protocol_types::hash::poseidon2_hash;
fn main(x: [Field; 4], y: pub Field) { assert(poseidon2_hash(x) == y); }
""",
    "hash6": """
use protocol_types::hash::poseidon2_hash;
fn main(x: [Field; 6], y: pub Field) { assert(poseidon2_hash(x) == y); }
""",
    "hash9": """
use protocol_types::hash::poseidon2_hash;
fn main(x: [Field; 9], y: pub Field) { assert(poseidon2_hash(x) == y); }
""",
    "merkle40": """
use protocol_types::merkle_tree::root::root_from_sibling_path;
fn main(leaf: Field, index: Field, path: [Field; 40], root: pub Field) {
    assert(root_from_sibling_path(leaf, index, path) == root);
}
""",
    "address": """
use protocol_types::{contract_instance::ContractInstance, traits::{Deserialize, ToField}};
use protocol_types::constants::CONTRACT_INSTANCE_LENGTH;
fn main(instance: [Field; CONTRACT_INSTANCE_LENGTH], address: pub Field) {
    let inst = ContractInstance::deserialize(instance);
    assert(inst.to_address().to_field() == address);
}
""",
    "address_plus_hash3": """
use protocol_types::{contract_instance::ContractInstance, hash::poseidon2_hash, traits::{Deserialize, ToField}};
use protocol_types::constants::CONTRACT_INSTANCE_LENGTH;
fn main(instance: [Field; CONTRACT_INSTANCE_LENGTH], preimage: [Field; 3], address: pub Field) {
    let inst = ContractInstance::deserialize(instance);
    assert(inst.to_address().to_field() == address);
    assert(poseidon2_hash(preimage) == inst.immutables_hash);
}
""",
}


def run(cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"{' '.join(map(str, cmd))} failed:\n{r.stdout}\n{r.stderr}")
    return r.stdout


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--nargo", default=os.path.expanduser("~/.nargo/bin/nargo"))
    ap.add_argument("--bb", default=os.path.expanduser("~/.aztec/current/node_modules/.bin/bb"))
    ap.add_argument("--protocol-types", required=True, help="path to noir-protocol-circuits/crates/types")
    ap.add_argument("--workdir", default=None)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    workdir = Path(args.workdir) if args.workdir else Path(run(["mktemp", "-d"]).strip())
    pt = os.path.abspath(args.protocol_types)
    results = {
        "nargo": run([args.nargo, "--version"]).splitlines()[0],
        "bb": run([args.bb, "--version"]).strip(),
        "programs": {},
    }
    print(f"nargo: {results['nargo']}\nbb: {results['bb']}\nworkdir: {workdir}\n")
    base = None
    print(f"{'program':20} {'circuit_size':>12} {'acir_opcodes':>12} {'minus baseline':>14}")
    for name, src in PROGRAMS.items():
        d = workdir / name
        (d / "src").mkdir(parents=True, exist_ok=True)
        (d / "Nargo.toml").write_text(
            f'[package]\nname = "{name}"\ntype = "bin"\nauthors = [""]\n[dependencies]\n'
            f'protocol_types = {{ path = "{pt}" }}\n'
        )
        (d / "src" / "main.nr").write_text(src)
        run([args.nargo, "compile", "--silence-warnings"], cwd=d)
        out = run([args.bb, "gates", "-b", f"target/{name}.json"], cwd=d)
        js = json.loads(out[out.index("{") :])
        f0 = js["functions"][0]
        size, acir = f0["circuit_size"], f0["acir_opcodes"]
        if base is None:
            base = size
        results["programs"][name] = {"circuit_size": size, "acir_opcodes": acir, "marginal": size - base}
        print(f"{name:20} {size:>12} {acir:>12} {size - base:>14}")
    if args.out:
        Path(args.out).write_text(json.dumps(results, indent=2))
        print(f"\nwrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
