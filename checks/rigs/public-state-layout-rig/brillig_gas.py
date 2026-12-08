#!/usr/bin/env python3
"""
brillig_gas.py -- price a Noir unconstrained function in AVM L2 gas from a Brillig listing.

WHY THIS EXISTS (read this if you are an AI helping someone lay out contract storage)
--------------------------------------------------------------------------------------
Public Aztec functions are compiled Noir -> Brillig -> AVM bytecode by `avm-transpiler`, and
the transpiler is almost one-to-one: each Brillig opcode becomes one AVM instruction, except
`ConditionalMov` (4 instructions) and the entry/exit stubs.  So the cheapest honest way to
find out what a `Packable::pack`/`unpack` implementation costs is:

    1. put the code in an `unconstrained fn main(...)` of a plain Noir binary package,
    2. `nargo compile --print-acir` and keep the "unconstrained func" listing,
    3. feed that listing to this script.

It prices every instruction with the v6 AVM gas table (constants.nr, aztec-packages `v6`),
adds the addressing surcharge (3 per `sp[...]` relative operand + 3 once per instruction that
has any), skips the entry stub (calldata copy / stop) and any unexecuted trap blocks, and
prints per-opcode counts and the total for the function body.

Limits: it does not execute the program, so for code with data-dependent branches it counts
every instruction on the main path once and excludes only trap subroutines.  Pack/unpack code
is straight-line, so that is exact for the intended use.  For loops, use `noir-profiler
execution-opcodes` instead.

Usage:
    nargo compile --print-acir 2>&1 | python3 brillig_gas.py [-v]
    python3 brillig_gas.py listing.txt
"""

from __future__ import annotations

import re
import sys
from collections import Counter
from typing import Dict, List, Tuple

# AVM v6 base L2 gas per opcode (constants.nr:1224-1270).  Addressing is added separately.
GAS = {
    "SET": 27,
    "CAST": 27,
    "MOV": 12,
    "ADD": 12,
    "SUB": 12,
    "MUL": 27,
    "DIV": 27,
    "FDIV": 225,
    "EQ": 12,
    "LT": 42,
    "LTE": 42,
    "AND": 12,
    "OR": 12,
    "XOR": 12,
    "NOT": 12,
    "SHL": 18,
    "SHR": 18,
    "JUMP": 9,
    "JUMPI": 9,
    "INTERNALCALL": 9,
    "INTERNALRETURN": 9,
    "RETURN": 9,
    "REVERT": 9,
    "POSEIDON2": 360,
    "TORADIXBE": 24,
    "CALLDATACOPY": 18,  # + 6 per field (dynamic)
    "FOREIGNCALL": 0,  # oracle call; in a real contract this is an SLOAD/SSTORE/etc. priced elsewhere
}
ADDR_BASE = 3  # AVM_ADDRESSING_BASE_RESOLUTION_L2_GAS, once per instruction with any relative operand
ADDR_REL = 3  # AVM_ADDRESSING_RELATIVE_L2_GAS, per relative operand
ADDR_IND = 3  # AVM_ADDRESSING_INDIRECT_L2_GAS, per indirect operand

BINOP = {
    "add": "ADD",
    "sub": "SUB",
    "mul": "MUL",
    "div": "DIV",
    "eq": "EQ",
    "lt": "LT",
    "lte": "LTE",
    "and": "AND",
    "or": "OR",
    "xor": "XOR",
    "shl": "SHL",
    "shr": "SHR",
}

LINE_RE = re.compile(r"^\s*(\d+):\s*(.*)$")


def classify(instr: str) -> Tuple[str, int, int]:
    """Return (avm_opcode, extra_dynamic_gas, indirect_operand_count) for one Brillig line."""
    s = instr.strip()
    s_nc = s.split("//")[0].strip()  # drop comments (e.g. trap message)
    if " = indirect const " in s_nc:
        return "SET", 0, 1
    if " = const " in s_nc:
        return "SET", 0, 0
    if " = cast " in s_nc:
        return "CAST", 0, 0
    if " = calldata copy " in s_nc:
        return "CALLDATACOPY", 0, 0
    if s_nc.startswith("stop"):
        return "RETURN", 0, 0
    if s_nc.startswith("trap"):
        return "REVERT", 0, 1
    if s_nc.startswith("return"):
        return "INTERNALRETURN", 0, 0
    if s_nc.startswith("call "):
        return "INTERNALCALL", 0, 0
    if s_nc.startswith("jump if"):
        return "JUMPI", 0, 0
    if s_nc.startswith("jump"):
        return "JUMP", 0, 0
    if " = not " in s_nc:
        return "NOT", 0, 0
    if " = load " in s_nc or s_nc.startswith("store"):
        return "MOV", 0, 1
    if "conditional mov" in s_nc or " = cmov" in s_nc:
        # transpiler emits JUMPI + MOV + JUMP + MOV
        return "CMOV", 0, 0
    if "poseidon2" in s_nc:
        return "POSEIDON2", 0, 2
    if "to_radix" in s_nc or "toradix" in s_nc:
        return "TORADIXBE", 3 * 32, 2
    if "foreign call" in s_nc:
        return "FOREIGNCALL", 0, 0
    m = re.search(r"=\s*(field|bool|u\d+|i\d+)?\s*(add|sub|mul|div|eq|lte|lt|and|or|xor|shl|shr)\s", s_nc)
    if m:
        typ, op = m.group(1), m.group(2)
        if typ == "field" and op == "div":
            return "FDIV", 0, 0
        return BINOP[op], 0, 0
    if re.match(r"^(sp\[\d+\]|@\d+)\s*=\s*(sp\[\d+\]|@\d+)\s*$", s_nc):
        return "MOV", 0, 0
    return "UNKNOWN", 0, 0


def relative_operands(instr: str) -> int:
    return len(re.findall(r"sp\[", instr.split("//")[0]))


def price(lines: List[Tuple[int, str]], verbose: bool = False) -> Tuple[Dict[str, int], int, int]:
    """lines: [(pc, text)] of one unconstrained function.  Returns (counts, body_gas, stub_gas)."""
    by_pc = dict(lines)
    pcs = sorted(by_pc)
    # 1. trap blocks: `indirect const ... // "msg"` followed by `trap` (+ optional `return`)
    trap_pcs = set()
    for pc in pcs:
        if " = indirect const " in by_pc[pc] and pc + 1 in by_pc and by_pc[pc + 1].strip().startswith("trap"):
            trap_pcs.update({pc, pc + 1})
            if pc + 2 in by_pc and by_pc[pc + 2].strip().startswith("return"):
                trap_pcs.add(pc + 2)
    # 2. entry stub: everything up to and including the first `stop`
    stub_end = next((pc for pc in pcs if by_pc[pc].strip().startswith("stop")), -1)
    counts: Counter = Counter()
    body_gas = stub_gas = 0
    for pc in pcs:
        text = by_pc[pc]
        if pc in trap_pcs:
            continue
        m = re.match(r"^\s*call\s+(\d+)", text.strip())
        if m and int(m.group(1)) in trap_pcs:
            continue  # the branch into the trap is not taken on the happy path
        op, dyn, ind = classify(text)
        rel = relative_operands(text)
        if op == "CMOV":
            gas = GAS["JUMPI"] + GAS["MOV"] * 2 + GAS["JUMP"] + 4 * (ADDR_BASE + ADDR_REL * max(1, rel // 2))
        else:
            gas = GAS.get(op, 0) + dyn + ind * ADDR_IND + (ADDR_BASE + ADDR_REL * rel if rel else 0)
        counts[op] += 1
        if pc <= stub_end:
            stub_gas += gas
        else:
            body_gas += gas
        if verbose:
            where = "stub" if pc <= stub_end else "body"
            print(f"{pc:4} {where} {op:14} {gas:5}  {text.strip()}")
    return counts, body_gas, stub_gas


def parse_listing(text: str) -> Dict[str, List[Tuple[int, str]]]:
    funcs: Dict[str, List[Tuple[int, str]]] = {}
    current = None
    for raw in text.splitlines():
        m = re.match(r"^unconstrained func (\d+): (\S+)", raw)
        if m:
            current = f"{m.group(1)}:{m.group(2)}"
            funcs[current] = []
            continue
        if current is None:
            continue
        lm = LINE_RE.match(raw)
        if lm:
            funcs[current].append((int(lm.group(1)), lm.group(2)))
        elif raw.strip() == "":
            continue
        else:
            current = None
    return funcs


def main(argv: List[str]) -> int:
    verbose = "-v" in argv
    args = [a for a in argv if a != "-v"]
    text = open(args[0]).read() if args else sys.stdin.read()
    funcs = parse_listing(text)
    if not funcs:
        print("no 'unconstrained func' listing found; run `nargo compile --print-acir`", file=sys.stderr)
        return 1
    for name, lines in funcs.items():
        counts, body, stub = price(lines, verbose)
        print(f"== {name}: body {body} L2 gas (entry stub {stub}), {sum(counts.values())} instructions priced")
        for op, n in sorted(counts.items(), key=lambda kv: -kv[1]):
            print(f"   {op:14} x{n}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
