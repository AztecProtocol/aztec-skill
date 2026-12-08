#!/usr/bin/env python3
"""
private_note_layout.py -- decide which PRIVATE values should share one note, and which kind of
note, so that the gas and proving work end users pay is minimised.

======================================================================================
HOW TO USE THIS WHEN HELPING SOMEONE WRITE A CONTRACT (read this first if you are an AI)
======================================================================================

Private state lives in notes.  A note is created (one note hash, usually one encrypted log),
later spent (one nullifier), and never edited in place.  Three facts drive every decision:

  1. Per-note costs are FLAT in the note's size up to 8 packed fields.  The encrypted log is
     always 16 fields (15 ciphertext + tag) and the note hash is one side effect, whatever N
     is.  So k values in k notes cost k times what they cost in one note.  Packing only adds
     Poseidon2 inputs (N + 4 per note hash) and, with constrained delivery, AES plaintext.
  2. A note has ONE owner: only the holder of the owner's nullifier key can spend it.  Values
     owned by different parties can never share a note.  Third parties can insert into a
     PrivateSet, but cannot change or remove what they inserted.
  3. Reading a PrivateMutable in a private function REWRITES it (nullify + recreate + log,
     private_mutable.nr:275-300), so a read costs the same as a write: ~27,700 L2 gas in a
     private-only tx.  Reading a PrivateImmutable costs only a read request (no gas).  Reading
     anything from a utility (unconstrained) function is free.

Consequences the search below exploits, and that you should check by hand:
  * Values the same owner reads or writes in the same functions should share a note: each
    extra note in the same function is another 11,700 (create) or 27,700 (rewrite) L2 gas.
  * Grouping a value into a note that other functions rewrite anyway is free for that value,
    and it makes the value's own readers pay a full rewrite if they did not already.
  * An immutable value read only alongside mutable ones can ride in the mutable note for
    free; an immutable value read on its own must stay in a PrivateImmutable, where reading it
    costs no gas at all.
  * Sharing a note raises contention: two txs from the same owner that both read the note
    conflict (the second cannot nullify a spent note).  The model does not price that.
  * Notes with > 8 packed fields do not fit a log.  Either split, bit-pack (custom Packable
    and manual property selectors), or store a hash of the struct in a 1-field note and
    deliver the preimage separately ("HASHED" modes below).  Hashing private data is sound
    because the reader is the owner and can be given the preimage off-chain.
  * Delivery mode is per note: offchain saves the log (2,500 L2 + 544 DA) but the recipient
    must get the ciphertext another way; onchain_constrained adds a 16,000-gas sequence
    nullifier per note and AES gates.

Step 1 - inventory private state: each value with its Noir type (or bits), its owner class
  (a label; values with different labels never share a note), mutability, and a scope for
  the element type of each PrivateSet / Owned / Map of notes.
Step 2 - inventory functions: kind private | utility | initializer; reads and writes (a write
  to any member rewrites the whole note); calls; actor; has_public (note hash and nullifier
  cost ~2x when the tx also has a public part); delivery.
Step 3 - run; read the per-function table; distrust anything the model does not know
  (ownership semantics, concurrency, who needs to see which values, partial notes).

What this does NOT model: PrivateSet selection/filter gates (scale with `limit`), balance-set
style many-notes-per-owner accounting, partial notes, handshakes on first contact, kernel reset
variant steps, key-validation requests, or anything about public state (see the sibling tool).

Usage:
    python3 private_note_layout.py spec.json [--json out.json] [--check-heuristic]
    python3 private_note_layout.py --example > spec.json
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
import random
import sys
from dataclasses import dataclass
from typing import Dict, FrozenSet, List, Optional, Sequence, Tuple

# ======================================================================================
# Constants with provenance.  constants.nr = aztec-packages v6.0.0-rc.6
# noir-projects/fnd/noir-protocol-circuits/crates/types/src/constants.nr;
# gas_meter.nr = crates/private-kernel-lib/src/components/gas_meter.nr;
# aztec-nr = aztec-node main noir-projects/aztec-nr/aztec/src.
# ======================================================================================
DEFAULT_GAS: Dict[str, float] = {
    # ---- per side effect, L2 gas, private-only tx (constants.nr:1215-1218; gas_meter.nr:51-68)
    "NOTE_HASH_L2": 9200,
    "NULLIFIER_L2": 16000,
    "PRIVATE_LOG_L2": 2500,  # per log, any length
    # ---- same, when the tx has a public component (charged at AVM rates; gas_meter.nr:28-34)
    "NOTE_HASH_L2_PUBLIC_TX": 19275,  # (261 + 1024) * 15
    "NULLIFIER_L2_PUBLIC_TX": 30800,  # (516 + 1024) * 20
    # ---- DA (constants.nr:1165-1167; gas_meter.nr:63-68)
    "DA_PER_FIELD": 32,
    "NOTE_HASH_DA": 32,
    "NULLIFIER_DA": 32,
    "NOTE_LOG_FIELDS": 16,  # tag + 15 ciphertext, fixed for any N <= 8 (aes128.nr:137-138)
    "LOG_DA_EXTRA_FIELD": 1,  # the meter adds one field per log (gas_meter.nr:64-67)
    "MAX_NOTE_PACKED_LEN": 8,  # MAX_MESSAGE_CONTENT_LEN(11) - 3 (messages/logs/note.nr:12,20)
    "LOG_PAYLOAD_FIELDS": 11,  # usable plaintext fields per extra log for a hashed preimage
    # ---- delivery
    "CONSTRAINED_DELIVERY_NULLIFIER": 1,  # onchain_constrained emits a sequence nullifier per send
    # ---- tx overheads, for context only
    "PRIVATE_TX_L2_OVERHEAD": 440000,
    "PUBLIC_TX_L2_OVERHEAD": 540000,
    # ---- fee weights (v6 sequencer prices DA at 0 today)
    "FEE_PER_L2_GAS": 1.0,
    "FEE_PER_DA_GAS": 0.0,
    # ---- proving work, UltraHonk gates. Measured values are recorded in data/public-state-gates.json.
    "GATES_PER_PERM": 75,
    "GATES_ADDRESS_DERIVATION": 4026,  # get_public_keys(owner) re-derives the owner's address when
    #   computing a nullifier (keys/getters/mod.nr:25-31); measured
    #   for ContractInstance::to_address, same shape (approximation)
    "GATES_AES_PER_FIELD": 0,  # constrained AES encryption per plaintext field: NOT MEASURED
    "GATES_AES_FIXED": 0,
    "PRIVATE_GATE_WEIGHT": 0.0,  # fee-equivalent of a gate; 0 = report only
    # ---- packing
    "FIELD_BITS": 254,
    "PACKED_FIELD_BITS": 253,
}

TYPE_BITS: Dict[str, int] = {
    "bool": 1,
    "u8": 8,
    "u16": 16,
    "u32": 32,
    "u64": 64,
    "u128": 128,
    "i8": 8,
    "i16": 16,
    "i32": 32,
    "i64": 64,
    "Field": 254,
    "AztecAddress": 254,
    "EthAddress": 254,
    "Point": 508,
}

DELIVERIES = ("onchain_unconstrained", "offchain", "onchain_constrained")


def perms(n_inputs: int) -> int:
    return max(1, math.ceil(n_inputs / 3))


# ======================================================================================
# Spec
# ======================================================================================
@dataclass(frozen=True)
class Variable:
    name: str
    bits: int
    immutable: bool
    owner: str
    scope: str


@dataclass(frozen=True)
class Function:
    name: str
    kind: str  # private | utility | initializer
    weight: float
    reads: FrozenSet[str]
    writes: FrozenSet[str]
    has_public: bool
    delivery: str


@dataclass
class Spec:
    variables: List[Variable]
    functions: List[Function]
    gas: Dict[str, float]
    scope_kinds: Dict[str, str]  # scope -> "var" (PrivateMutable/PrivateImmutable) | "set" (PrivateSet elements)


def load_spec(d: dict) -> Spec:
    gas = dict(DEFAULT_GAS)
    gas.update(d.get("gas", {}))
    actors = {"default": 1.0}
    actors.update(d.get("actors", {}))
    scope_kinds = {"": "var"}
    scope_kinds.update(d.get("scope_kinds", {}))
    variables = []
    for v in d["variables"]:
        typ = v.get("type", "Field")
        bits = int(v["bits"]) if "bits" in v else TYPE_BITS.get(typ)
        if bits is None:
            raise ValueError(f"variable {v['name']}: unknown type {typ!r}; give bits")
        variables.append(
            Variable(
                v["name"],
                bits,
                v.get("mutability", "mutable") == "immutable",
                v.get("owner", "owner"),
                v.get("scope", ""),
            )
        )
    names = {v.name for v in variables}
    functions = []
    for f in d["functions"]:
        kind = f.get("kind", "private")
        actor = f.get("actor", "default")
        if actor not in actors:
            raise ValueError(f"function {f['name']}: unknown actor {actor!r}")
        reads, writes = set(f.get("reads", [])), set(f.get("writes", []))
        if "*" in writes:
            writes = set(names)
        if "*" in reads:
            reads = set(names)
        for n in reads | writes:
            if n not in names:
                raise ValueError(f"function {f['name']}: unknown variable {n!r}")
        if kind == "initializer":
            writes |= reads
            reads = set()
        delivery = f.get("delivery", "onchain_unconstrained")
        if delivery not in DELIVERIES:
            raise ValueError(f"function {f['name']}: delivery must be one of {DELIVERIES}")
        functions.append(
            Function(
                f["name"],
                kind,
                float(f.get("calls", 1)) * actors[actor],
                frozenset(reads),
                frozenset(writes),
                bool(f.get("has_public", False)),
                delivery,
            )
        )
    return Spec(variables, functions, gas, scope_kinds)


# ======================================================================================
# Atoms (same idea as the public tool: merge identical access signatures, safe)
# ======================================================================================
@dataclass
class Atom:
    idx: int
    members: Tuple[str, ...]
    member_bits: Tuple[int, ...]
    bits: int
    immutable: bool
    owner: str
    scope: str
    readers: FrozenSet[int]  # private fns reading
    writers: FrozenSet[int]  # private fns + initializer writing

    @property
    def signature(self):
        return (self.scope, self.owner, self.immutable, self.readers, self.writers)


def split_pieces(spec: Spec) -> List[Atom]:
    pieces = []
    for v in spec.variables:
        rd = frozenset(i for i, f in enumerate(spec.functions) if f.kind == "private" and v.name in f.reads)
        wr = frozenset(
            i for i, f in enumerate(spec.functions) if f.kind in ("private", "initializer") and v.name in f.writes
        )
        non_init_writers = [i for i in wr if spec.functions[i].kind != "initializer"]
        if v.immutable and non_init_writers:
            raise ValueError(
                f"immutable variable {v.name!r} is written by {[spec.functions[i].name for i in non_init_writers]}"
            )
        pieces.append(Atom(0, (v.name,), (v.bits,), v.bits, v.immutable, v.owner, v.scope, rd, wr))
    for i, p in enumerate(pieces):
        p.idx = i
    return pieces


def build_atoms(spec: Spec) -> List[Atom]:
    g = spec.gas
    by_sig: Dict[tuple, List[Atom]] = {}
    for p in split_pieces(spec):
        by_sig.setdefault(p.signature, []).append(p)
    atoms: List[Atom] = []
    for group in by_sig.values():
        group.sort(key=lambda a: -a.bits)
        bins: List[Atom] = []
        for p in group:
            for b in bins:
                # merge while the group still fits a single note (8 packed fields)
                if pack_fields(b.member_bits + p.member_bits, g) <= g["MAX_NOTE_PACKED_LEN"]:
                    b.members += p.members
                    b.member_bits += p.member_bits
                    b.bits += p.bits
                    break
            else:
                bins.append(
                    Atom(0, p.members, p.member_bits, p.bits, p.immutable, p.owner, p.scope, p.readers, p.writers)
                )
        atoms.extend(bins)
    for i, a in enumerate(atoms):
        a.idx = i
    return atoms


def pack_fields(bit_sizes: Sequence[int], g: Dict[str, float]) -> int:
    """Packed field count with first-fit-decreasing bit packing (hand-written Packable)."""
    bins: List[int] = []
    for b in sorted(bit_sizes, reverse=True):
        if b > g["PACKED_FIELD_BITS"]:
            bins.extend([int(g["FIELD_BITS"])] * math.ceil(b / g["FIELD_BITS"]))
            continue
        for i, used in enumerate(bins):
            if used + b <= g["PACKED_FIELD_BITS"]:
                bins[i] = used + b
                break
        else:
            bins.append(b)
    return max(1, len(bins))


# ======================================================================================
# Modes
# ======================================================================================
IMM = "IMM"  # PrivateImmutable<Note>: init once; private read = read request only
MUT = "MUT"  # PrivateMutable<Note>: private read or write = nullify + recreate (+ log)
SET = "SET"  # PrivateSet element: write = insert a note; read = pop (nullify) it
IMM_H = "IMM_HASHED"  # PrivateImmutable<1 field = H(members)>; preimage delivered separately
MUT_H = "MUT_HASHED"
MODES = (IMM, MUT, SET, IMM_H, MUT_H)

MODE_HELP = {
    IMM: "PrivateImmutable<Note> (one note, N packed fields). Private read: read request + recompute hash, no gas. Init: init nullifier + note + log.",
    MUT: "PrivateMutable<Note>. Any private read OR write nullifies and recreates the note (+ log). Init: init nullifier + note + log.",
    SET: "PrivateSet<Note> element. Write = insert (note + log); read = pop (nullifier). Anyone may insert; only the owner pops.",
    IMM_H: "PrivateImmutable<Field> holding poseidon2(packed members); preimage kept by the owner (capsule / extra logs). For > 8 fields.",
    MUT_H: "PrivateMutable<Field> holding poseidon2(packed members); every read/write rewrites; preimage delivered separately.",
}


@dataclass
class Cost:
    l2: float = 0.0
    da: float = 0.0
    gates: float = 0.0

    def __add__(self, o):
        return Cost(self.l2 + o.l2, self.da + o.da, self.gates + o.gates)

    def scaled(self, w):
        return Cost(self.l2 * w, self.da * w, self.gates * w)

    def fee(self, g):
        return self.l2 * g["FEE_PER_L2_GAS"] + self.da * g["FEE_PER_DA_GAS"] + self.gates * g["PRIVATE_GATE_WEIGHT"]


def cell_feasible(atoms: List[Atom], mode: str, spec: Spec) -> Optional[str]:
    g = spec.gas
    scope, owner = atoms[0].scope, atoms[0].owner
    if any(a.scope != scope for a in atoms):
        return "cross-scope"
    if any(a.owner != owner for a in atoms):
        return "different owners cannot share a note (one nullifier key per note)"
    kind = spec.scope_kinds.get(scope, "var")
    all_imm = all(a.immutable for a in atoms)
    nf = pack_fields([b for a in atoms for b in a.member_bits], g)
    if mode in (IMM, MUT, SET) and nf > g["MAX_NOTE_PACKED_LEN"]:
        return f"{nf} packed fields exceed MAX_NOTE_PACKED_LEN={int(g['MAX_NOTE_PACKED_LEN'])}"
    if mode == SET and kind != "set":
        return "SET mode only for scopes declared as PrivateSet element types"
    if mode != SET and kind == "set":
        return "PrivateSet element types must use SET mode"
    if mode in (IMM, IMM_H) and not all_imm:
        return "contains mutable members"
    return None


def side_effect_gas(f: Function, g: Dict[str, float]) -> Tuple[float, float]:
    """(note hash L2, nullifier L2) for this function's tx shape."""
    if f.has_public:
        return g["NOTE_HASH_L2_PUBLIC_TX"], g["NULLIFIER_L2_PUBLIC_TX"]
    return g["NOTE_HASH_L2"], g["NULLIFIER_L2"]


def create_cost(f: Function, n_fields: int, hashed: bool, n_members: int, g: Dict[str, float]) -> Cost:
    """Emit one note (hash + delivery) with N packed fields."""
    nh, nf_l2 = side_effect_gas(f, g)
    c = Cost(nh, g["NOTE_HASH_DA"], 0.0)
    stored_fields = 1 if hashed else n_fields
    # note hash: separator + slot + packed + owner + randomness; plus the randomness hash
    c.gates += g["GATES_PER_PERM"] * (perms(stored_fields + 4) + 1)
    if hashed:
        c.gates += g["GATES_PER_PERM"] * perms(n_fields)  # hashing the preimage
    if f.delivery != "offchain":
        c.l2 += g["PRIVATE_LOG_L2"]
        c.da += (g["NOTE_LOG_FIELDS"] + g["LOG_DA_EXTRA_FIELD"]) * g["DA_PER_FIELD"]
        c.gates += g["GATES_PER_PERM"] * 2  # tag derivation stays constrained
        if f.delivery == "onchain_constrained":
            c.gates += g["GATES_AES_FIXED"] + g["GATES_AES_PER_FIELD"] * (stored_fields + 4)
            if g["CONSTRAINED_DELIVERY_NULLIFIER"]:
                c.l2 += nf_l2
                c.da += g["NULLIFIER_DA"]
        if hashed:
            # the preimage itself must reach the owner: extra logs unless delivered off-chain
            extra_logs = math.ceil(n_fields / g["LOG_PAYLOAD_FIELDS"])
            c.l2 += extra_logs * g["PRIVATE_LOG_L2"]
            c.da += extra_logs * (g["NOTE_LOG_FIELDS"] + g["LOG_DA_EXTRA_FIELD"]) * g["DA_PER_FIELD"]
    return c


def nullify_cost(f: Function, g: Dict[str, float]) -> Cost:
    """Spend one note: read request (free) + nullifier.  Gates: recompute hash for the read
    request (siloed + unique for settled notes), re-derive owner address, nullifier hash."""
    _, nf_l2 = side_effect_gas(f, g)
    return Cost(nf_l2, g["NULLIFIER_DA"], g["GATES_ADDRESS_DERIVATION"] + g["GATES_PER_PERM"] * 3)


def read_request_cost(n_fields: int, hashed: bool, g: Dict[str, float]) -> Cost:
    stored = 1 if hashed else n_fields
    gates = g["GATES_PER_PERM"] * (perms(stored + 4) + 2)  # inner hash + siloed + unique
    if hashed:
        gates += g["GATES_PER_PERM"] * perms(n_fields)
    return Cost(0.0, 0.0, gates)


def cell_cost_per_function(atoms: List[Atom], mode: str, spec: Spec) -> Dict[int, Cost]:
    g = spec.gas
    mbits = [b for a in atoms for b in a.member_bits]
    n_fields = pack_fields(mbits, g)
    hashed = mode in (IMM_H, MUT_H)
    readers = frozenset().union(*(a.readers for a in atoms))
    writers = frozenset().union(*(a.writers for a in atoms))
    out: Dict[int, Cost] = {}
    for fi in readers | writers:
        f = spec.functions[fi]
        c = Cost()
        reads_here, writes_here = fi in readers, fi in writers
        if f.kind == "initializer":
            c = c + create_cost(f, n_fields, hashed, len(mbits), g)
            if mode != SET:
                _, nf_l2 = side_effect_gas(f, g)
                c.l2 += nf_l2  # initialization nullifier (private_immutable.nr:66-71, private_mutable.nr:85-90)
                c.da += g["NULLIFIER_DA"]
                c.gates += g["GATES_PER_PERM"]
        elif mode in (IMM, IMM_H):
            c = c + read_request_cost(n_fields, hashed, g)
        elif mode in (MUT, MUT_H):
            # read or write: nullify the current note and create the replacement
            c = (
                c
                + read_request_cost(n_fields, hashed, g)
                + nullify_cost(f, g)
                + create_cost(f, n_fields, hashed, len(mbits), g)
            )
        elif mode == SET:
            if writes_here:
                c = c + create_cost(f, n_fields, hashed, len(mbits), g)
            if reads_here:
                c = c + read_request_cost(n_fields, hashed, g) + nullify_cost(f, g)
        out[fi] = c
    return out


def cell_total(atoms: List[Atom], mode: str, spec: Spec) -> Tuple[float, Cost]:
    tot = Cost()
    for fi, c in cell_cost_per_function(atoms, mode, spec).items():
        tot = tot + c.scaled(spec.functions[fi].weight)
    return tot.fee(spec.gas), tot


# ======================================================================================
# Search (set partitioning; exact subset DP per scope+owner, heuristic beyond exact_limit)
# ======================================================================================
@dataclass
class Cell:
    atoms: List[Atom]
    mode: str

    @property
    def members(self):
        return [m for a in self.atoms for m in a.members]


@dataclass
class Layout:
    cells: List[Cell]
    objective: float
    total: Cost
    method: str


_CACHE: Dict[Tuple[int, FrozenSet[int]], Tuple[Optional[str], float]] = {}


def best_mode(atoms: List[Atom], spec: Spec) -> Tuple[Optional[str], float]:
    key = (id(spec), frozenset(a.idx for a in atoms))
    if key in _CACHE:
        return _CACHE[key]
    best, bc = None, math.inf
    for m in MODES:
        if cell_feasible(atoms, m, spec) is None:
            c, _ = cell_total(atoms, m, spec)
            if c < bc:
                best, bc = m, c
    _CACHE[key] = (best, bc)
    return best, bc


def exact(atoms: List[Atom], spec: Spec) -> Tuple[List[Cell], float]:
    n = len(atoms)
    full = (1 << n) - 1
    bc = {mask: best_mode([atoms[i] for i in range(n) if mask >> i & 1], spec) for mask in range(1, full + 1)}
    dp = [math.inf] * (full + 1)
    choice: List[Optional[Tuple[int, str]]] = [None] * (full + 1)
    dp[0] = 0.0
    for mask in range(1, full + 1):
        low = mask & -mask
        rest = mask ^ low
        sub = rest
        while True:
            block = sub | low
            mode, c = bc[block]
            if mode is not None and dp[mask ^ block] + c < dp[mask]:
                dp[mask] = dp[mask ^ block] + c
                choice[mask] = (block, mode)
            if sub == 0:
                break
            sub = (sub - 1) & rest
    cells, mask = [], full
    while mask:
        block, mode = choice[mask]
        cells.append(Cell([atoms[i] for i in range(n) if block >> i & 1], mode))
        mask ^= block
    return cells, dp[full]


def heuristic(atoms: List[Atom], spec: Spec, seed: int = 0, restarts: int = 20) -> Tuple[List[Cell], float]:
    rng = random.Random(seed)

    def evaluate(blocks):
        total, modes = 0.0, []
        for b in blocks:
            m, c = best_mode(b, spec)
            if m is None:
                return math.inf, []
            total += c
            modes.append(m)
        return total, modes

    best_blocks, best_cost, best_modes = None, math.inf, []
    for r in range(restarts):
        blocks = [[a] for a in atoms]
        if r:
            rng.shuffle(blocks)
            for _ in range(rng.randrange(0, len(atoms))):
                if len(blocks) < 2:
                    break
                i, j = rng.sample(range(len(blocks)), 2)
                blocks[i] = blocks[i] + blocks[j]
                del blocks[j]
        cost, modes = evaluate(blocks)
        if cost == math.inf:
            continue
        improved = True
        while improved:
            improved = False
            for i, j in itertools.combinations(range(len(blocks)), 2):
                cand = [b for k, b in enumerate(blocks) if k not in (i, j)] + [blocks[i] + blocks[j]]
                c2, m2 = evaluate(cand)
                if c2 < cost - 1e-9:
                    blocks, cost, modes, improved = cand, c2, m2, True
                    break
            if improved:
                continue
            for i, b in enumerate(blocks):
                targets = list(range(len(blocks))) + ([len(blocks)] if len(b) > 1 else [])
                for a in b:
                    for t in targets:
                        if t == i:
                            continue
                        cand = [list(x) for x in blocks]
                        cand[i] = [x for x in cand[i] if x is not a]
                        (cand.append([a]) if t == len(blocks) else cand[t].append(a))
                        cand = [x for x in cand if x]
                        c2, m2 = evaluate(cand)
                        if c2 < cost - 1e-9:
                            blocks, cost, modes, improved = cand, c2, m2, True
                            break
                    if improved:
                        break
                if improved:
                    break
        if cost < best_cost:
            best_blocks, best_cost, best_modes = blocks, cost, modes
    return [Cell(b, m) for b, m in zip(best_blocks, best_modes)], best_cost


def optimise(spec: Spec, exact_limit: int = 13, seed: int = 0) -> Layout:
    groups: Dict[Tuple[str, str], List[Atom]] = {}
    for a in build_atoms(spec):
        groups.setdefault((a.scope, a.owner), []).append(a)
    cells, objective, methods = [], 0.0, []
    for (scope, owner), atoms in groups.items():
        label = f"{scope or 'top'}/{owner}"
        if len(atoms) <= exact_limit:
            cs, c = exact(atoms, spec)
            methods.append(f"{label}:exact(n={len(atoms)})")
        else:
            cs, c = heuristic(atoms, spec, seed)
            methods.append(f"{label}:heuristic(n={len(atoms)})")
        cells.extend(cs)
        objective += c
    total = sum((cell_total(c.atoms, c.mode, spec)[1] for c in cells), Cost())
    return Layout(cells, objective, total, ", ".join(methods))


def naive_layout(spec: Spec) -> Layout:
    """One note per value: PrivateImmutable for immutables, PrivateMutable otherwise (SET in set scopes)."""
    cells = []
    for p in split_pieces(spec):
        kind = spec.scope_kinds.get(p.scope, "var")
        mode = SET if kind == "set" else (IMM if p.immutable else MUT)
        cells.append(Cell([p], mode))
    obj = sum(cell_total(c.atoms, c.mode, spec)[0] for c in cells)
    total = sum((cell_total(c.atoms, c.mode, spec)[1] for c in cells), Cost())
    return Layout(cells, obj, total, "naive")


# ======================================================================================
# Reporting
# ======================================================================================
def per_function(layout: Layout, spec: Spec) -> Dict[str, Cost]:
    acc = {f.name: Cost() for f in spec.functions}
    for c in layout.cells:
        for fi, cc in cell_cost_per_function(c.atoms, c.mode, spec).items():
            acc[spec.functions[fi].name] = acc[spec.functions[fi].name] + cc
    return acc


def fmt(x: float) -> str:
    return "0" if x == 0 else (f"{x:,.0f}" if abs(x) >= 1000 else f"{x:.0f}")


def report(spec: Spec, best: Layout, naive: Layout, out=sys.stdout) -> None:
    g = spec.gas
    p = lambda *a: print(*a, file=out)
    p("=" * 78)
    p("PRIVATE NOTE LAYOUT")
    p("=" * 78)
    p(f"fee weights: L2 x{g['FEE_PER_L2_GAS']}, DA x{g['FEE_PER_DA_GAS']}, private gate x{g['PRIVATE_GATE_WEIGHT']}")
    p(f"method: {best.method}")
    p()
    p(f"{'layout':10} {'weighted L2':>14} {'weighted DA':>12} {'weighted gates':>15} {'objective':>12}")
    for name, L in (("naive", naive), ("optimal", best)):
        p(f"{name:10} {fmt(L.total.l2):>14} {fmt(L.total.da):>12} {fmt(L.total.gates):>15} {fmt(L.objective):>12}")
    if naive.objective > 0:
        p(f"saving vs naive: {100 * (1 - best.objective / naive.objective):.1f}%")
    if (
        g["GATES_AES_PER_FIELD"] == 0
        and g["GATES_AES_FIXED"] == 0
        and any(f.delivery == "onchain_constrained" for f in spec.functions)
    ):
        p("WARNING: constrained AES encryption gates are NOT MEASURED and counted as 0;")
        p("         gate totals for onchain_constrained functions are understated.")
    p()
    p("-" * 78)
    p("NOTES (optimal)")
    p("-" * 78)
    for i, c in enumerate(sorted(best.cells, key=lambda c: (c.atoms[0].scope, c.atoms[0].owner, c.mode))):
        mbits = [b for a in c.atoms for b in a.member_bits]
        p(
            f"[{i}] {c.mode:10} scope={c.atoms[0].scope or 'top-level'} owner={c.atoms[0].owner} packed_fields={pack_fields(mbits, g)} bits={sum(mbits)}"
        )
        p(f"     members: {', '.join(c.members)}")
        p(f"     -> {MODE_HELP[c.mode]}")
    p()
    p("-" * 78)
    p("PER-FUNCTION COST (unweighted, attributable to private state)")
    p("-" * 78)
    pb, pn = per_function(best, spec), per_function(naive, spec)
    p(
        f"{'function':24} {'kind':11} {'weight':>8} | {'naive L2':>10} {'DA':>6} {'gates':>7} | {'optimal L2':>10} {'DA':>6} {'gates':>7}"
    )
    for f in spec.functions:
        a, b = pn[f.name], pb[f.name]
        p(
            f"{f.name:24} {f.kind:11} {f.weight:>8.3g} | {fmt(a.l2):>10} {fmt(a.da):>6} {fmt(a.gates):>7} | {fmt(b.l2):>10} {fmt(b.da):>6} {fmt(b.gates):>7}"
        )
    p()
    p(
        "Context: a private-only tx pays 440,000 L2 gas before any note; one with a public part 540,000 + 20,000 per call."
    )
    p(
        "Per note (private-only tx, on-chain unconstrained log): create 11,700 L2 / 576 DA; nullify 16,000 / 32; rewrite 27,700 / 608."
    )


def to_json(layout: Layout, spec: Spec) -> dict:
    return {
        "method": layout.method,
        "objective": layout.objective,
        "weighted_total": {"l2": layout.total.l2, "da": layout.total.da, "gates": layout.total.gates},
        "notes": [
            {
                "mode": c.mode,
                "scope": c.atoms[0].scope,
                "owner": c.atoms[0].owner,
                "members": c.members,
                "packed_fields": pack_fields([b for a in c.atoms for b in a.member_bits], spec.gas),
            }
            for c in layout.cells
        ],
        "per_function": {k: {"l2": v.l2, "da": v.da, "gates": v.gates} for k, v in per_function(layout, spec).items()},
    }


# ======================================================================================
# Example: a subscription app with per-user private settings and a private token balance set
# ======================================================================================
def example_spec() -> dict:
    return {
        "_comment": [
            "owner: a label for who holds the nullifier key; values with different owners never share a note.",
            "scope: '' for top-level Owned<...>/PrivateMutable/PrivateImmutable values; name the element type of each PrivateSet and declare it in scope_kinds as 'set'.",
            "functions: kind = private | utility | initializer; has_public = the tx also has a public part (note hash / nullifier cost ~2x); delivery = onchain_unconstrained | offchain | onchain_constrained.",
            "A private read of a PrivateMutable costs a full rewrite; a read of a PrivateImmutable costs no gas; utility reads are free.",
        ],
        "actors": {"user": 1.0, "operator": 0.1},
        "gas": {"FEE_PER_DA_GAS": 0.0, "PRIVATE_GATE_WEIGHT": 0.0},
        "scope_kinds": {"balances": "set"},
        "variables": [
            {"name": "sub.expiry", "type": "u32", "owner": "user"},
            {"name": "sub.tier", "type": "u8", "owner": "user"},
            {"name": "sub.credits", "type": "u64", "owner": "user"},
            {"name": "sub.referrer", "type": "AztecAddress", "owner": "user", "mutability": "immutable"},
            {"name": "sub.joined_at", "type": "u32", "owner": "user", "mutability": "immutable"},
            {"name": "op.fee_recipient", "type": "AztecAddress", "owner": "operator"},
            {"name": "op.fee_bps", "type": "u16", "owner": "operator"},
            {"name": "bal.amount", "type": "u128", "owner": "user", "scope": "balances"},
            {"name": "bal.memo", "type": "u32", "owner": "user", "scope": "balances"},
        ],
        "functions": [
            {
                "name": "subscribe",
                "kind": "initializer",
                "calls": 1000,
                "actor": "user",
                "writes": ["sub.expiry", "sub.tier", "sub.credits", "sub.referrer", "sub.joined_at"],
            },
            {
                "name": "renew",
                "kind": "private",
                "calls": 12000,
                "actor": "user",
                "reads": ["sub.expiry", "sub.tier"],
                "writes": ["sub.expiry"],
            },
            {
                "name": "use_credit",
                "kind": "private",
                "calls": 50000,
                "actor": "user",
                "reads": ["sub.expiry", "sub.credits"],
                "writes": ["sub.credits"],
            },
            {
                "name": "prove_membership",
                "kind": "private",
                "calls": 20000,
                "actor": "user",
                "reads": ["sub.referrer", "sub.joined_at"],
            },
            {
                "name": "set_fees",
                "kind": "private",
                "calls": 10,
                "actor": "operator",
                "reads": ["op.fee_recipient", "op.fee_bps"],
                "writes": ["op.fee_bps"],
            },
            {
                "name": "pay",
                "kind": "private",
                "calls": 50000,
                "actor": "user",
                "has_public": True,
                "reads": ["bal.amount", "bal.memo"],
                "writes": ["bal.amount", "bal.memo"],
            },
            {"name": "view_subscription", "kind": "utility", "calls": 100000, "actor": "user", "reads": ["*"]},
        ],
    }


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec", nargs="?")
    ap.add_argument("--example", action="store_true")
    ap.add_argument("--json", metavar="OUT")
    ap.add_argument("--exact-limit", type=int, default=13)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--check-heuristic", action="store_true")
    args = ap.parse_args(argv)
    if args.example:
        json.dump(example_spec(), sys.stdout, indent=2)
        print()
        return 0
    if not args.spec:
        ap.error("spec file required (or --example)")
    with open(args.spec) as fh:
        spec = load_spec(json.load(fh))
    best = optimise(spec, args.exact_limit, args.seed)
    naive = naive_layout(spec)
    report(spec, best, naive)
    if args.check_heuristic:
        _CACHE.clear()
        h = optimise(spec, 0, args.seed)
        print(
            f"\nheuristic objective {fmt(h.objective)} vs chosen {fmt(best.objective)} ({'match' if abs(h.objective - best.objective) < 1e-6 else 'DIFFER'})"
        )
    if args.json:
        with open(args.json, "w") as fh:
            json.dump({"optimal": to_json(best, spec), "naive": to_json(naive, spec)}, fh, indent=2)
        print(f"\nwrote {args.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
