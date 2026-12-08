#!/usr/bin/env python3
"""
measure_packing.py -- generate hand-packed `Packable`-style pack/unpack code for many member
type combinations, compile each with nargo, and price the Brillig with brillig_gas.py.

This is how the PACK/UNPACK constants in public_state_layout.py were obtained.  Re-run it
whenever the Noir compiler or the AVM gas table changes:

    python3 measure_packing.py --nargo ~/.nargo/bin/nargo --out measurements.json

How the generated code packs (this is also the recommended way to hand-write `Packable`):

  * total width <= 128 bits  -> "u128 route": cast the Field to u128, then shift/mask/cast per
    member.  Pack is the reverse: cast each member to u128, shift, OR, cast to Field.
  * 129..253 bits           -> "field route": low half `packed as u128` (truncating cast), high
    half `((packed - lo as Field) / 2^128) as u128` (one FDIV, 225 gas), then the u128 route
    on each half.  Members never straddle the 128-bit boundary.
  * bool members are extracted as `((v >> s) & 1) == 1` and packed as `b as u128`.
  * a lone Field / AztecAddress member is a plain cast and cannot share a slot.

Each variant is compiled twice: once as `unpack` (main(packed: Field) -> pub Struct) and once
as `pack` (main(struct) -> pub Field).  The baseline "derive" variant is one Field per member
(`m as Field` / `f as ty`), which is what `#[derive(Packable)]` does today.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import brillig_gas  # noqa: E402

BITS = {"bool": 1, "u8": 8, "u16": 16, "u32": 32, "u64": 64, "u128": 128, "i8": 8, "i16": 16, "i32": 32, "i64": 64}

VARIANTS: Dict[str, List[str]] = {
    "flags3": ["bool", "bool", "bool"],
    "bool_u8": ["bool", "u8"],
    "u8_u16_u32": ["u8", "u16", "u32"],
    "mixed5": ["bool", "u8", "u16", "u32", "u64"],
    "u32x4": ["u32", "u32", "u32", "u32"],
    "u64x2": ["u64", "u64"],
    "u64_bool": ["u64", "bool"],
    "u128_u64": ["u128", "u64"],  # field route (Asset-style)
    "u128_bool": ["u128", "bool"],  # field route (Order-style)
    "u64x3": ["u64", "u64", "u64"],  # field route
    "u128_u64_u32_bool": ["u128", "u64", "u32", "bool"],  # field route, 4 members
    "u64_alone": ["u64"],
    "u128_alone": ["u128"],
    "bool_alone": ["bool"],
}


def layout(types: List[str]) -> Tuple[List[Tuple[str, int, int]], str]:
    """Assign (type, half, shift) for each member. half 0 = low u128, half 1 = high u128."""
    total = sum(BITS[t] for t in types)
    route = "u128" if total <= 128 else "field"
    out = []
    half, off = 0, 0
    for t in types:
        if off + BITS[t] > 128:
            half, off = half + 1, 0
            assert half <= 1, "more than 253 bits"
        out.append((t, half, off))
        off += BITS[t]
    return out, route


def gen_unpack(types: List[str]) -> str:
    lay, route = layout(types)
    fields = ", ".join(f"m{i}: {t}" for i, (t, _, _) in enumerate(lay))
    body = []
    if route == "u128":
        body.append("    let lo = packed as u128;")
    else:
        body.append("    let lo = packed as u128;")
        body.append("    let hi = ((packed - (lo as Field)) / 340282366920938463463374607431768211456) as u128;")
    last_in_half = {}
    for i, (t, h, s) in enumerate(lay):
        last_in_half[h] = i
    for i, (t, h, s) in enumerate(lay):
        src = "lo" if h == 0 else "hi"
        is_top = i == last_in_half[h]
        shifted = src if s == 0 else f"({src} >> {s})"
        if t == "bool":
            body.append(f"    let m{i} = ({shifted} & 1) == 1;")
        elif is_top:
            body.append(f"    let m{i} = {shifted} as {t};")
        else:
            mask = (1 << BITS[t]) - 1
            body.append(f"    let m{i} = ({shifted} & {mask}) as {t};")
    ret = ", ".join(f"m{i}" for i in range(len(lay)))
    # same signature as Packable::unpack(packed: [Field; N]) with N = 1
    return (
        f"struct S {{ {fields} }}\nunconstrained fn main(fields: [Field; 1]) -> pub S {{\n    let packed = fields[0];\n"
        + "\n".join(body)
        + f"\n    S {{ {ret} }}\n}}\n"
    )


def gen_pack(types: List[str]) -> str:
    lay, route = layout(types)
    params = ", ".join(f"m{i}: {t}" for i, (t, _, _) in enumerate(lay))
    body = []
    for h in (0, 1):
        terms = [f"((m{i} as u128) << {s})" if s else f"(m{i} as u128)" for i, (t, hh, s) in enumerate(lay) if hh == h]
        if terms:
            body.append(f"    let v{h}: u128 = " + " | ".join(terms) + ";")
    # same signature as Packable::pack(self) -> [Field; N] with N = 1
    if route == "u128":
        body.append("    [v0 as Field]")
    else:
        body.append("    [(v0 as Field) + (v1 as Field) * 340282366920938463463374607431768211456]")
    return f"unconstrained fn main({params}) -> pub [Field; 1] {{\n" + "\n".join(body) + "\n}\n"


def gen_derive_unpack(types: List[str]) -> str:
    fields = ", ".join(f"m{i}: {t}" for i, t in enumerate(types))
    body = "\n".join(
        f"    let m{i} = packed[{i}] as {t};" if t != "bool" else f"    let m{i} = packed[{i}] == 1;"
        for i, t in enumerate(types)
    )
    ret = ", ".join(f"m{i}" for i in range(len(types)))
    return f"struct S {{ {fields} }}\nunconstrained fn main(packed: [Field; {len(types)}]) -> pub S {{\n{body}\n    S {{ {ret} }}\n}}\n"


def gen_derive_pack(types: List[str]) -> str:
    params = ", ".join(f"m{i}: {t}" for i, t in enumerate(types))
    elems = ", ".join(f"m{i} as Field" for i in range(len(types)))
    return f"unconstrained fn main({params}) -> pub [Field; {len(types)}] {{\n    [{elems}]\n}}\n"


def compile_and_price(nargo: str, workdir: Path, name: str, src: str) -> Tuple[int, Dict[str, int]]:
    d = workdir / name
    (d / "src").mkdir(parents=True, exist_ok=True)
    (d / "Nargo.toml").write_text(f'[package]\nname = "{name}"\ntype = "bin"\nauthors = [""]\n[dependencies]\n')
    (d / "src" / "main.nr").write_text(src)
    r = subprocess.run([nargo, "compile", "--silence-warnings", "--print-acir"], cwd=d, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"{name}: nargo failed:\n{r.stderr}\n--- source ---\n{src}")
    funcs = brillig_gas.parse_listing(r.stdout + r.stderr)
    (d / "listing.txt").write_text(r.stdout)
    assert len(funcs) == 1, f"{name}: expected one unconstrained function, got {list(funcs)}"
    counts, body, _ = brillig_gas.price(next(iter(funcs.values())))
    return body, dict(counts)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--nargo", default=os.path.expanduser("~/.nargo/bin/nargo"))
    ap.add_argument("--workdir", default=None, help="where to write the generated packages (default: a temp dir)")
    ap.add_argument("--out", default=None, help="write results JSON here")
    args = ap.parse_args()
    workdir = (
        Path(args.workdir)
        if args.workdir
        else Path(subprocess.run(["mktemp", "-d"], capture_output=True, text=True).stdout.strip())
    )
    nargo_ver = subprocess.run([args.nargo, "--version"], capture_output=True, text=True).stdout.strip().splitlines()[0]
    results = {"nargo": nargo_ver, "variants": {}}
    print(f"nargo: {nargo_ver}\nworkdir: {workdir}\n")
    print(
        f"{'variant':22} {'types':34} {'bits':>4} {'route':5} | {'unpack':>7} {'pack':>6} | {'derive unpack':>13} {'derive pack':>11}"
    )
    for name, types in VARIANTS.items():
        lay, route = layout(types)
        bits = sum(BITS[t] for t in types)
        u, uc = compile_and_price(args.nargo, workdir, f"{name}_unpack", gen_unpack(types))
        p, pc = compile_and_price(args.nargo, workdir, f"{name}_pack", gen_pack(types))
        du, _ = compile_and_price(args.nargo, workdir, f"{name}_dunpack", gen_derive_unpack(types))
        dp, _ = compile_and_price(args.nargo, workdir, f"{name}_dpack", gen_derive_pack(types))
        results["variants"][name] = {
            "types": types,
            "bits": bits,
            "route": route,
            "unpack_gas": u,
            "pack_gas": p,
            "unpack_ops": uc,
            "pack_ops": pc,
            "derive_unpack_gas": du,
            "derive_pack_gas": dp,
        }
        print(f"{name:22} {','.join(types):34} {bits:>4} {route:5} | {u:>7} {p:>6} | {du:>13} {dp:>11}")
    if args.out:
        Path(args.out).write_text(json.dumps(results, indent=2))
        print(f"\nwrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
