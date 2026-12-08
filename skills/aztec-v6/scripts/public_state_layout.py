#!/usr/bin/env python3
"""
public_state_layout.py -- decide how to pack (and, for constants, hash) an Aztec contract's
PUBLIC state so that the gas end users pay is minimised.

======================================================================================
HOW TO USE THIS WHEN HELPING SOMEONE WRITE A CONTRACT (read this first if you are an AI)
======================================================================================

This is an aid, not an oracle.  It prices the state-access part of each public function
under the v6 AVM gas table and searches layouts exhaustively, but it only knows what you
put in the spec and it models a handful of idioms.  Use it to (a) get the orders of
magnitude right, (b) find non-obvious slot sharing in contracts with many small values,
and (c) decide where constants live.  Then read the per-function table and sanity-check
it against the contract.

Step 1 - inventory the public state.
  * List every fixed-size public state variable with its Noir type (bool, u8..u128,
    i8..i64, Field, AztecAddress, EthAddress) or a `bits` width for anything else.
  * A struct stored in one variable is several variables here: one per member.  That is
    the whole point: the tool decides which members should share a Field.
  * `Map<K, V>`: list V's members with `scope: "<map name>"`.  Members of different maps,
    or of a map and the top level, can never share a slot, and a map entry is V's slots
    per key.  Dynamic arrays: same, one scope per element type.
  * `mutability: "immutable"` for anything written only by the initializer (or never, if
    the contract is initializerless).  Constants are where hashing helps; see modes.
  * `DelayedPublicMutable` is NOT modelled: it has a fixed 2N+2-slot layout and delay
    semantics.  A mutable variable read from a private function needs it; the tool
    refuses that input and tells you so.

Step 2 - inventory the functions.
  * kind: public | private | initializer | utility.  utility is free; private can only
    read immutables (historical reads).
  * reads / writes: the variables (members) a function touches, INCLUDING those touched
    inside internal helpers and libraries it calls.  A function that calls another
    public function of the same contract pays that callee's accesses too (and a 9,936-gas
    CALL, not modelled).  Writes of a packed slot where only some members change are
    priced as read-modify-write automatically.
  * calls: expected relative call counts over the contract's life.  Exact values do not
    matter; ratios do (1000 transfers per mint, one deployment).
  * actor: who pays and how much they care.  `actors` maps names to price-sensitivity
    weights.  Retail users 1.0, an admin who cares little about fees 0.1, the deployer 0.01.  The
    objective is sum over functions of calls * actor weight * gas.

Step 3 - run it, then read the report critically.
  * The per-tx fixed overhead is 540,000 L2 gas (+20,000 per enqueued call).  Any saving
    under ~5,000 per call is below 1% of what the user pays; say so rather than
    recommending contortions.
  * SSTORE is 33,140 L2 gas, SLOAD 1,290, a Poseidon2 permutation 366.  Only the number
    of slots WRITTEN per function moves the needle.  Reads and hashing are rounding error.
  * The winning move is almost always: members written together share a Field (saves a
    whole SSTORE); members merely read together share a Field (saves an SLOAD, ~1,290).
  * Hashing MUTABLE state is unsound in public and is disabled by default (see
    ALLOW_HASHED_MUTABLE).  Hashing CONSTANTS is sound; the three sound homes are
    PublicImmutable<T>, PublicImmutable<Field> holding the hash, and immutables_hash.
  * Private costs are in UltraHonk gates (proving time), not gas.  There is no protocol
    exchange rate; `--sweep-private-weight` shows at which rate the constants' layout
    flips.

Step 4 - when the model is not enough, measure.
  * `brillig_gas.py`: paste any Packable impl into an unconstrained main, run
    `nargo compile --print-acir | python3 brillig_gas.py`, and you get its AVM L2 gas.
  * `measure_packing.py` regenerates the PACK/UNPACK constants below; `measure_gates.py`
    regenerates the PRIVATE_* gate constants.  Both record the toolchain they used.

What this does NOT model: nested-call gas, revert risk, calldata size limits (16,000
fields per tx), the 63-unique-slot write cap per tx, DelayedPublicMutable, dynamic
arrays, event/log design, fee asset choice, L1 costs, or anything about private notes.

Usage:
    python3 public_state_layout.py spec.json
    python3 public_state_layout.py spec.json --json out.json --check-heuristic
    python3 public_state_layout.py spec.json --sweep-private-weight
    python3 public_state_layout.py --example > spec.json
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
# Gas and gate constants.  Every number here has a provenance comment.  Override any of
# them via the "gas" object in the spec.
# ======================================================================================
DEFAULT_GAS: Dict[str, float] = {
    # ---- AVM opcodes, L2 gas ("mana").  aztec-packages v6 @ 0219f11d81 (2026-10-20),
    #      noir-projects/fnd/noir-protocol-circuits/crates/types/src/constants.nr:1224-1288.
    "SLOAD": 1290,  # AVM_SLOAD_BASE_L2_GAS = 129*10.  No warm/cold discount.
    "SSTORE_L2": 33140,  # AVM_SSTORE_BASE_L2_GAS = (633 + 1024 storage premium) * 20.
    #   Same for a new leaf and for an update.
    "SSTORE_DA": 64,  # AVM_SSTORE_DYN_DA_GAS: 2 fields * 32 bytes, charged on the
    #   FIRST write to a slot within a tx only (written-slots tree).
    "POSEIDON2_PERM": 366,  # 360 + 2 indirect operands * 3.  One permutation absorbs 3 fields.
    "HASH_PER_PERM_OVERHEAD": 60,  # sponge bookkeeping per absorbed block (ADDs, loop), estimate
    "HASH_FIXED": 60,  # iv SET, state init, result MOV, estimate
    "CALLDATACOPY_BASE": 18,  # + 6 per field.  Public calldata is NOT published to DA.
    "CALLDATACOPY_PER_FIELD": 6,
    "GETCONTRACTINSTANCE": 6108,  # 1527*4.  How a public fn obtains immutables_hash.
    "NULLIFIEREXISTS": 903,  # 129*7.  PublicImmutable.read adds one; read_unsafe skips it.
    "EMITNULLIFIER_L2": 30800,  # (516 + 1024) * 20.  PublicImmutable.initialize emits one.
    "EMITNULLIFIER_DA": 32,
    "EMITPUBLICLOG_BASE_L2": 15,  # + 3 per field; DA 64 + 32 per field.  Publishes a preimage.
    "EMITPUBLICLOG_PER_FIELD_L2": 3,
    "EMITPUBLICLOG_BASE_DA": 64,
    "EMITPUBLICLOG_PER_FIELD_DA": 32,
    "EQ": 12,
    # ---- Pack / unpack arithmetic, L2 gas.  MEASURED with measure_packing.py on nargo
    #      1.0.0-beta.22 (aztec-node pins 1.0.0-rc.3; same codegen family), priced with the
    #      v6 table including relative-addressing surcharges; see data/public-state-packing.json.
    #      Linear fits over 2..5 members, max error ~35 gas.  The cost is high because the
    #      compiler wraps every shift in an overflow check (SET+LT+JUMPI ~100 gas) and turns
    #      `& mask` into two CASTs.  Still: one SLOAD = ~4 members' worth of unpacking.
    #   "u128 route": total <= 128 bits, members live in one u128.
    "UNPACK_PER_MEMBER_U128": 300,
    "UNPACK_FIXED_U128": 170,
    "PACK_PER_MEMBER_U128": 230,
    "PACK_FIXED_U128": 180,
    #   "field route": 129..253 bits, split into two u128 halves with one FDIV (225).
    "UNPACK_PER_MEMBER_FIELD": 304,
    "UNPACK_FIXED_FIELD": 123,
    "PACK_PER_MEMBER_FIELD": 245,
    "PACK_FIXED_FIELD": 42,
    #   one member alone in its slot (a plain cast each way, plus array in/out)
    "UNPACK_SINGLE": 450,
    "PACK_SINGLE": 375,
    #   one Field per member (what #[derive(Packable)] emits), used for multi-slot structs
    "UNPACK_PER_MEMBER_DERIVE": 226,
    "UNPACK_FIXED_DERIVE": 65,
    "PACK_PER_MEMBER_DERIVE": 81,
    "PACK_FIXED_DERIVE": 315,
    # ---- Fee weights.  The v6 sequencer currently sets fee_per_da_gas = 0
    #      (labs/yarn-project/sequencer-client/src/global_variable_builder/global_builder.ts:69-72).
    "FEE_PER_L2_GAS": 1.0,
    "FEE_PER_DA_GAS": 0.0,
    # ---- Private side: UltraHonk gates (proving time on the sender's device, not fees).
    #      MEASURED with measure_gates.py on a pre-v6 toolchain (the deprecated 5.x line;
    #      exact versions in data/public-state-gates.json), whose address preimage already
    #      includes immutables_hash. Backend-version dependent: use as ratios.
    "GATES_PER_PERM": 75,  # poseidon2_hash of 1..3 fields = 75, 4..6 = 150, 9 = 226
    "GATES_MERKLE_40": 3136,  # root_from_sibling_path over 40 levels (public data tree)
    "GATES_ADDRESS_DERIVATION": 4026,  # ContractInstance::to_address: 5 hashes + scalar mul + add.
    #   What get_contract_instance costs in a private fn.
    "GATES_NULLIFIER_READ_REQUEST": 0,  # PublicImmutable.read (private) pushes an initialization-
    #   nullifier read request that the kernel's reset circuit proves
    #   with a 40-level path.  The reset circuit comes in size
    #   variants (private_kernel_reset_variants.json: tail variants
    #   with every dimension at 4/8/16/32/64, and a payment-shaped one
    #   with 8 settled nullifier reads), and the PXE picks the smallest
    #   that fits the tx.  So the marginal cost of one more request is
    #   STEPWISE: zero while the variant already chosen has spare
    #   capacity, a jump to the next variant otherwise.  Default 0 for
    #   the typical case; set ~3136 to charge one path per request.
    # Fee-equivalent (L2 gas) of one gate.  No protocol rate exists.  0 = report only.
    # For scale: a full private tx is ~0.5-2M gates; 3,136 gates is ~0.3% of that.
    "PRIVATE_GATE_WEIGHT": 0.0,
    # Each preimage field a private caller passes into an enqueued public call is hashed into
    # the call's args hash (one permutation per 3 fields).  1 = count it on the public row.
    "PRIVATE_ARGS_HASH": 1,
    # ---- Packing capacity
    "FIELD_BITS": 254,  # a lone Field / AztecAddress fills a slot
    "PACKED_FIELD_BITS": 253,  # bit-packed members together must stay below the modulus
    "U128_ROUTE_BITS": 128,  # at or below this, members share one u128 (cheaper route)
    # ---- Hashed MUTABLE groups are OFF by default.  Public calldata is fixed when the private
    #      part of the tx is proven against a historical anchor block, so any write to the group
    #      between that anchor and inclusion fails every in-flight reader's hash check: the tx
    #      reverts and the sender still pays.  Only enable for groups whose writes are announced
    #      with a delay longer than the max anchor-to-inclusion window and whose private callers
    #      bound expiration_timestamp accordingly (DelayedPublicMutable-style).
    "ALLOW_HASHED_MUTABLE": 0,
}

# Noir type -> packed bit width.  Field-sized types fill a slot and cannot share one.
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
    "ContractClassId": 254,
}


def poseidon_perms(n_fields: int) -> int:
    """Permutations for a Poseidon2 sponge hash of n fields (rate 3, noir-lang/poseidon)."""
    return max(1, math.ceil(n_fields / 3))


def hash_gates(n_fields: int, g: Dict[str, float]) -> float:
    return poseidon_perms(n_fields) * g["GATES_PER_PERM"]


# ======================================================================================
# Spec model
# ======================================================================================
@dataclass(frozen=True)
class Variable:
    name: str
    typ: str
    bits: int
    immutable: bool
    scope: str  # "" = top-level contract storage; anything else = a Map value / array element


@dataclass(frozen=True)
class Function:
    name: str
    kind: str  # "public" | "private" | "initializer" | "utility"
    weight: float  # calls * actor_weight
    reads: FrozenSet[str]
    writes: FrozenSet[str]


@dataclass
class Spec:
    variables: List[Variable]
    functions: List[Function]
    gas: Dict[str, float]
    actors: Dict[str, float]


def load_spec(d: dict) -> Spec:
    gas = dict(DEFAULT_GAS)
    gas.update(d.get("gas", {}))
    actors = {"default": 1.0}
    actors.update(d.get("actors", {}))
    variables = []
    for v in d["variables"]:
        typ = v.get("type", "Field")
        if "bits" in v:
            bits = int(v["bits"])
        elif "fields" in v:
            bits = int(v["fields"]) * int(gas["FIELD_BITS"])
        elif typ in TYPE_BITS:
            bits = TYPE_BITS[typ]
        else:
            raise ValueError(f"variable {v['name']}: unknown type {typ!r}; give `bits` or `fields`")
        variables.append(
            Variable(
                name=v["name"],
                typ=typ,
                bits=bits,
                immutable=(v.get("mutability", "mutable") == "immutable"),
                scope=v.get("scope", ""),
            )
        )
    names = {v.name for v in variables}
    functions = []
    for f in d["functions"]:
        kind = f.get("kind", "public")
        actor = f.get("actor", "default")
        if actor not in actors:
            raise ValueError(f"function {f['name']}: unknown actor {actor!r}")
        calls = float(f.get("calls", 1))
        reads = set(f.get("reads", []))
        writes = set(f.get("writes", []))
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
        if kind == "private" and writes:
            raise ValueError(f"private function {f['name']} cannot write public state")
        functions.append(
            Function(
                name=f["name"],
                kind=kind,
                weight=calls * actors[actor],
                reads=frozenset(reads),
                writes=frozenset(writes),
            )
        )
    return Spec(variables, functions, gas, actors)


# ======================================================================================
# Atoms: variables (or 254-bit chunks of wide variables) merged when their access
# signature is identical.  Merging identical-signature variables never increases any
# function's cost, so it is a safe pre-reduction that keeps the exact search small.
# ======================================================================================
@dataclass
class Atom:
    idx: int
    members: Tuple[str, ...]  # variable names (a wide variable appears as name#k)
    member_bits: Tuple[int, ...]  # one entry per member, for pack/unpack pricing
    bits: int
    immutable: bool
    scope: str
    readers_pub: FrozenSet[int]  # function indices (public/initializer) reading
    writers_pub: FrozenSet[int]
    readers_priv: FrozenSet[int]

    @property
    def signature(self):
        return (self.scope, self.immutable, self.readers_pub, self.writers_pub, self.readers_priv)


def split_pieces(spec: Spec) -> List[Atom]:
    """One piece per variable, or per FIELD_BITS-wide chunk of a wide variable."""
    g = spec.gas
    pieces: List[Atom] = []
    for v in spec.variables:
        rp = frozenset(
            i for i, f in enumerate(spec.functions) if f.kind in ("public", "initializer") and v.name in f.reads
        )
        wp = frozenset(
            i for i, f in enumerate(spec.functions) if f.kind in ("public", "initializer") and v.name in f.writes
        )
        rv = frozenset(i for i, f in enumerate(spec.functions) if f.kind == "private" and v.name in f.reads)
        if rv and not v.immutable:
            raise ValueError(
                f"variable {v.name!r} is mutable but read by private function(s) "
                f"{[spec.functions[i].name for i in rv]}; that needs DelayedPublicMutable, "
                f"which has its own fixed layout and is outside this model. Mark it immutable or drop the private read."
            )
        bits, k = v.bits, 0
        while bits > 0:
            chunk = min(bits, int(g["FIELD_BITS"]))
            name = v.name if v.bits <= g["FIELD_BITS"] else f"{v.name}#{k}"
            pieces.append(Atom(0, (name,), (chunk,), chunk, v.immutable, v.scope, rp, wp, rv))
            bits -= chunk
            k += 1
    for i, p in enumerate(pieces):
        p.idx = i
    return pieces


def build_atoms(spec: Spec) -> List[Atom]:
    g = spec.gas
    pieces = split_pieces(spec)
    by_sig: Dict[tuple, List[Atom]] = {}
    for p in pieces:
        by_sig.setdefault(p.signature, []).append(p)
    atoms: List[Atom] = []
    for sig, group in by_sig.items():
        group.sort(key=lambda a: -a.bits)
        bins: List[Atom] = []
        for p in group:
            for b in bins:
                if b.bits + p.bits <= g["PACKED_FIELD_BITS"]:
                    b.members += p.members
                    b.member_bits += p.member_bits
                    b.bits += p.bits
                    break
            else:
                bins.append(
                    Atom(
                        0,
                        p.members,
                        p.member_bits,
                        p.bits,
                        p.immutable,
                        p.scope,
                        p.readers_pub,
                        p.writers_pub,
                        p.readers_priv,
                    )
                )
        atoms.extend(bins)
    for i, a in enumerate(atoms):
        a.idx = i
    return atoms


def pack_slots(bit_sizes: Sequence[int], g: Dict[str, float]) -> int:
    """First-fit-decreasing bin packing of member widths into Fields. Returns slot count."""
    bins: List[int] = []
    for b in sorted(bit_sizes, reverse=True):
        for i, used in enumerate(bins):
            if used + b <= g["PACKED_FIELD_BITS"]:
                bins[i] = used + b
                break
        else:
            bins.append(b)
    return max(1, len(bins))


# ======================================================================================
# Pack / unpack pricing from the measured fits.
# ======================================================================================
def unpack_gas(member_bits: Sequence[int], g: Dict[str, float]) -> float:
    m = len(member_bits)
    total = sum(member_bits)
    if m == 1:
        return g["UNPACK_SINGLE"]
    if total <= g["U128_ROUTE_BITS"]:
        return g["UNPACK_PER_MEMBER_U128"] * m + g["UNPACK_FIXED_U128"]
    if total <= g["PACKED_FIELD_BITS"]:
        return g["UNPACK_PER_MEMBER_FIELD"] * m + g["UNPACK_FIXED_FIELD"]
    return g["UNPACK_PER_MEMBER_DERIVE"] * m + g["UNPACK_FIXED_DERIVE"]  # multi-slot struct


def pack_gas(member_bits: Sequence[int], g: Dict[str, float]) -> float:
    m = len(member_bits)
    total = sum(member_bits)
    if m == 1:
        return g["PACK_SINGLE"]
    if total <= g["U128_ROUTE_BITS"]:
        return g["PACK_PER_MEMBER_U128"] * m + g["PACK_FIXED_U128"]
    if total <= g["PACKED_FIELD_BITS"]:
        return g["PACK_PER_MEMBER_FIELD"] * m + g["PACK_FIXED_FIELD"]
    return g["PACK_PER_MEMBER_DERIVE"] * m + g["PACK_FIXED_DERIVE"]


def hash_cost(n_fields: int, g: Dict[str, float]) -> float:
    return poseidon_perms(n_fields) * (g["POSEIDON2_PERM"] + g["HASH_PER_PERM_OVERHEAD"]) + g["HASH_FIXED"]


def calldata_cost(n_fields: int, g: Dict[str, float]) -> float:
    return g["CALLDATACOPY_BASE"] + n_fields * g["CALLDATACOPY_PER_FIELD"]


def log_cost(n_fields: int, g: Dict[str, float]) -> Tuple[float, float]:
    return (
        g["EMITPUBLICLOG_BASE_L2"] + n_fields * g["EMITPUBLICLOG_PER_FIELD_L2"],
        g["EMITPUBLICLOG_BASE_DA"] + n_fields * g["EMITPUBLICLOG_PER_FIELD_DA"],
    )


# ======================================================================================
# Cell modes.  A cell is a set of members stored together; the mode says how.
# ======================================================================================
RAW_M = "RAW_M"  # PublicMutable<S>: members bit-packed into one Field by a hand-written Packable.
RAW_I = "RAW_I"  # PublicImmutable<S>: same, plus WithHash slot + init nullifier; private-readable.
HASH_M = "HASH_M"  # PublicMutable<Field> = poseidon2(packed members); preimage via calldata. OPT-IN.
HASH_I = "HASH_I"  # PublicImmutable<Field> = poseidon2(packed members); private-readable.
IMM = "IMM"  # members committed in the contract instance's immutables_hash (one per contract).
MODES = (RAW_M, RAW_I, HASH_M, HASH_I, IMM)

MODE_HELP = {
    RAW_M: "PublicMutable<S> with a hand-written `impl Packable for S` (N=1 if <=253 bits). derive(Packable) does NOT bit-pack.",
    RAW_I: "PublicImmutable<S> with a hand-written Packable. Adds a WithHash slot and an init nullifier; readable from private.",
    HASH_M: "PublicMutable<Field> = poseidon2_hash(pack(members)); callers pass the preimage; emit it in a public log on write. "
    "WARNING: any write between a sender's anchor block and inclusion reverts their tx. Only with delayed, announced writes.",
    HASH_I: "PublicImmutable<Field> = poseidon2_hash(pack(members)); callers pass the preimage (from the init log); readable from private.",
    IMM: "immutables_hash = poseidon2_hash(pack(members)); public: get_contract_instance_immutables_hash_avm + caller-supplied preimage; "
    "private: get_contract_instance (address re-derivation) + preimage from a capsule.",
}


@dataclass
class CellCost:
    l2: float = 0.0
    da: float = 0.0
    gates: float = 0.0  # private proving work

    def __add__(self, o: "CellCost") -> "CellCost":
        return CellCost(self.l2 + o.l2, self.da + o.da, self.gates + o.gates)

    def scaled(self, w: float) -> "CellCost":
        return CellCost(self.l2 * w, self.da * w, self.gates * w)

    def fee(self, g: Dict[str, float]) -> float:
        return self.l2 * g["FEE_PER_L2_GAS"] + self.da * g["FEE_PER_DA_GAS"] + self.gates * g["PRIVATE_GATE_WEIGHT"]


def cell_feasible(atoms: List[Atom], mode: str, g: Dict[str, float]) -> Optional[str]:
    """None if the cell is allowed in this mode, else why not."""
    scope = atoms[0].scope
    if any(a.scope != scope for a in atoms):
        return "cross-scope"
    all_imm = all(a.immutable for a in atoms)
    priv_read = any(a.readers_priv for a in atoms)
    total_bits = sum(a.bits for a in atoms)
    if mode in (RAW_M, RAW_I):
        # One slot normally.  Several slots only when every member shares one access signature,
        # i.e. the cell is a struct always read/written whole (PublicMutable<S> with N > 1).
        over = (len(atoms) > 1 and total_bits > g["PACKED_FIELD_BITS"]) or (
            len(atoms) == 1 and total_bits > g["FIELD_BITS"]
        )
        if over and len({a.signature for a in atoms}) > 1:
            return "does not fit one Field and members have different access patterns"
    if mode == RAW_M and priv_read:
        return "PublicMutable is not readable from private functions"
    if mode in (RAW_I, HASH_I, IMM) and not all_imm:
        return "contains mutable members"
    if mode == HASH_M:
        if priv_read:
            return "PublicMutable is not readable from private functions"
        if not g.get("ALLOW_HASHED_MUTABLE", 0):
            return (
                "hashed mutable groups are disabled (stale-preimage reverts); set gas.ALLOW_HASHED_MUTABLE=1 to opt in"
            )
    if mode == IMM and scope != "":
        return "immutables_hash is contract-level; cannot hold Map values"
    return None


def cell_fields(atoms: List[Atom], g: Dict[str, float]) -> int:
    if len(atoms) > 1:
        return pack_slots([b for a in atoms for b in a.member_bits], g)
    return max(1, math.ceil(atoms[0].bits / g["FIELD_BITS"]))


def cell_cost_per_function(atoms: List[Atom], mode: str, spec: Spec) -> Dict[int, CellCost]:
    """Unweighted cost each function pays because of this cell, in this mode."""
    g = spec.gas
    mbits = [b for a in atoms for b in a.member_bits]
    n_fields = cell_fields(atoms, g)
    up, pk = unpack_gas(mbits, g), pack_gas(mbits, g)
    readers_pub = frozenset().union(*(a.readers_pub for a in atoms))
    writers_pub = frozenset().union(*(a.writers_pub for a in atoms))
    readers_priv = frozenset().union(*(a.readers_priv for a in atoms))
    out: Dict[int, CellCost] = {}

    for fi in readers_pub | writers_pub | readers_priv:
        f = spec.functions[fi]
        c = CellCost()
        reads_here = fi in readers_pub
        writes_here = fi in writers_pub
        writes_all = writes_here and all(fi in a.writers_pub for a in atoms)
        is_init = f.kind == "initializer"

        if f.kind == "private":
            # Historical read of public state from a private function: proving work only.
            if mode == RAW_I:
                # WithHash: one 40-level proof of the hash slot + rehash the preimage, plus the
                # initialization-nullifier read request proven by the kernel.
                c.gates += g["GATES_MERKLE_40"] + hash_gates(n_fields, g) + g["GATES_NULLIFIER_READ_REQUEST"]
            elif mode == HASH_I:
                c.gates += (
                    g["GATES_MERKLE_40"]
                    + hash_gates(1, g)
                    + hash_gates(n_fields, g)
                    + g["GATES_NULLIFIER_READ_REQUEST"]
                )
            elif mode == IMM:
                c.gates += g["GATES_ADDRESS_DERIVATION"] + hash_gates(n_fields, g)
            out[fi] = c
            continue

        if mode in (RAW_M, RAW_I):
            if is_init:
                c.l2 += n_fields * g["SSTORE_L2"] + pk
                c.da += n_fields * g["SSTORE_DA"]
                if mode == RAW_I:
                    c.l2 += g["SSTORE_L2"] + hash_cost(n_fields, g) + g["EMITNULLIFIER_L2"]
                    c.da += g["SSTORE_DA"] + g["EMITNULLIFIER_DA"]
            else:
                need_read = reads_here or (writes_here and not writes_all)
                if need_read:
                    c.l2 += n_fields * g["SLOAD"] + up
                    if mode == RAW_I:
                        c.l2 += g["NULLIFIEREXISTS"]
                if writes_here:
                    c.l2 += n_fields * g["SSTORE_L2"] + pk
                    c.da += n_fields * g["SSTORE_DA"]

        elif mode in (HASH_M, HASH_I):
            ll2, lda = log_cost(n_fields, g)
            if is_init:
                c.l2 += pk + hash_cost(n_fields, g) + g["SSTORE_L2"] + ll2
                c.da += g["SSTORE_DA"] + lda
                if mode == HASH_I:
                    c.l2 += g["SSTORE_L2"] + hash_cost(1, g) + g["EMITNULLIFIER_L2"]
                    c.da += g["SSTORE_DA"] + g["EMITNULLIFIER_DA"]
            else:
                need_read = reads_here or (writes_here and not writes_all)
                if need_read:
                    c.l2 += calldata_cost(n_fields, g) + hash_cost(n_fields, g) + g["SLOAD"] + g["EQ"] + up
                    if mode == HASH_I:
                        c.l2 += g["NULLIFIEREXISTS"]
                    if g["PRIVATE_ARGS_HASH"]:
                        c.gates += hash_gates(n_fields, g)  # the enqueuing private caller's args hash
                if writes_here:
                    c.l2 += pk + hash_cost(n_fields, g) + g["SSTORE_L2"] + ll2
                    c.da += g["SSTORE_DA"] + lda

        elif mode == IMM:
            if is_init:
                ll2, lda = log_cost(n_fields, g)  # publish the preimage at deployment
                c.l2 += ll2
                c.da += lda
            elif writes_here:
                raise AssertionError("IMM cells cannot be written after init")
            else:
                c.l2 += g["GETCONTRACTINSTANCE"] + calldata_cost(n_fields, g) + hash_cost(n_fields, g) + g["EQ"] + up
                if g["PRIVATE_ARGS_HASH"]:
                    c.gates += hash_gates(n_fields, g)
        out[fi] = c
    return out


def cell_total(atoms: List[Atom], mode: str, spec: Spec) -> Tuple[float, CellCost]:
    per_f = cell_cost_per_function(atoms, mode, spec)
    tot = CellCost()
    for fi, c in per_f.items():
        tot = tot + c.scaled(spec.functions[fi].weight)
    return tot.fee(spec.gas), tot


# ======================================================================================
# Optimisation: set partitioning with additive block costs.
#   exact     : subset DP in O(3^n) over the atoms of one scope (n <= exact_limit)
#   heuristic : greedy agglomerative merging + local search (larger n)
# The general problem is NP-hard (bin packing is the special case of one function reading
# everything), but real contracts have few distinct access signatures, so exact is fine.
# ======================================================================================
@dataclass
class Cell:
    atoms: List[Atom]
    mode: str

    @property
    def members(self) -> List[str]:
        return [m for a in self.atoms for m in a.members]


@dataclass
class Layout:
    cells: List[Cell]
    objective: float
    total: CellCost
    method: str


_MODE_CACHE: Dict[Tuple[int, FrozenSet[int], bool], Tuple[Optional[str], float]] = {}


def best_mode_for_block(atoms: List[Atom], spec: Spec, allow_imm: bool) -> Tuple[Optional[str], float]:
    key = (id(spec), frozenset(a.idx for a in atoms), allow_imm)
    hit = _MODE_CACHE.get(key)
    if hit is not None:
        return hit
    best, best_cost = None, math.inf
    for mode in MODES:
        if mode == IMM and not allow_imm:
            continue
        if cell_feasible(atoms, mode, spec.gas) is not None:
            continue
        cost, _ = cell_total(atoms, mode, spec)
        if cost < best_cost:
            best, best_cost = mode, cost
    _MODE_CACHE[key] = (best, best_cost)
    return best, best_cost


def optimise_scope_exact(atoms: List[Atom], spec: Spec, imm_available: bool) -> Tuple[List[Cell], float]:
    n = len(atoms)
    full = (1 << n) - 1
    block_cost: Dict[int, Tuple[Optional[str], float]] = {}
    block_cost_imm: Dict[int, Tuple[Optional[str], float]] = {}
    for mask in range(1, full + 1):
        sub = [atoms[i] for i in range(n) if mask >> i & 1]
        block_cost[mask] = best_mode_for_block(sub, spec, allow_imm=False)
        if imm_available:
            if cell_feasible(sub, IMM, spec.gas) is None:
                block_cost_imm[mask] = (IMM, cell_total(sub, IMM, spec)[0])
            else:
                block_cost_imm[mask] = (None, math.inf)
    INF = math.inf
    dp = [[INF, INF] for _ in range(full + 1)]
    choice: List[List[Optional[Tuple[int, str, int]]]] = [[None, None] for _ in range(full + 1)]
    dp[0][0] = 0.0
    for mask in range(1, full + 1):
        low = mask & -mask
        rest = mask ^ low
        sub = rest
        while True:
            block = sub | low
            remainder = mask ^ block
            mode, c = block_cost[block]
            if mode is not None:
                for flag in (0, 1):
                    if dp[remainder][flag] + c < dp[mask][flag]:
                        dp[mask][flag] = dp[remainder][flag] + c
                        choice[mask][flag] = (block, mode, flag)
            if imm_available:
                mode_i, c_i = block_cost_imm[block]
                if mode_i is not None and dp[remainder][0] + c_i < dp[mask][1]:
                    dp[mask][1] = dp[remainder][0] + c_i
                    choice[mask][1] = (block, IMM, 0)
            if sub == 0:
                break
            sub = (sub - 1) & rest
    flag = 0 if dp[full][0] <= dp[full][1] else 1
    best = dp[full][flag]
    cells: List[Cell] = []
    mask = full
    while mask:
        block, mode, prev_flag = choice[mask][flag]
        cells.append(Cell([atoms[i] for i in range(n) if block >> i & 1], mode))
        mask ^= block
        flag = prev_flag
    return cells, best


def optimise_scope_heuristic(
    atoms: List[Atom], spec: Spec, imm_available: bool, seed: int = 0, restarts: int = 20
) -> Tuple[List[Cell], float]:
    rng = random.Random(seed)

    def evaluate(blocks: List[List[Atom]]) -> Tuple[float, List[str]]:
        base, modes, savings = 0.0, [], []
        for b in blocks:
            m, c = best_mode_for_block(b, spec, allow_imm=False)
            if m is None:
                return math.inf, []
            base += c
            modes.append(m)
            if imm_available and cell_feasible(b, IMM, spec.gas) is None:
                savings.append((c - cell_total(b, IMM, spec)[0], len(savings)))
            else:
                savings.append((-math.inf, len(savings)))
        if imm_available:
            s, i = max(savings)
            if s > 0:
                base -= s
                modes[i] = IMM
        return base, modes

    best_blocks, best_cost, best_modes = None, math.inf, []
    for r in range(restarts):
        blocks = [[a] for a in atoms]
        if r > 0:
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
                        if t == len(blocks):
                            cand.append([a])
                        else:
                            cand[t].append(a)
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
    atoms = build_atoms(spec)
    scopes: Dict[str, List[Atom]] = {}
    for a in atoms:
        scopes.setdefault(a.scope, []).append(a)
    cells: List[Cell] = []
    objective = 0.0
    methods = []
    for scope, group in scopes.items():
        imm_ok = scope == ""
        if len(group) <= exact_limit:
            cs, cost = optimise_scope_exact(group, spec, imm_ok)
            methods.append(f"{scope or 'top'}:exact(n={len(group)})")
        else:
            cs, cost = optimise_scope_heuristic(group, spec, imm_ok, seed=seed)
            methods.append(f"{scope or 'top'}:heuristic(n={len(group)})")
        cells.extend(cs)
        objective += cost
    total = sum((cell_total(c.atoms, c.mode, spec)[1] for c in cells), CellCost())
    return Layout(cells, objective, total, ", ".join(methods))


def naive_layout(spec: Spec) -> Layout:
    """One slot per variable (what derive(Packable) gives), PublicMutable for mutables and
    PublicImmutable for immutables.  The 'do nothing clever' baseline."""
    cells: List[Cell] = [Cell([p], RAW_I if p.immutable else RAW_M) for p in split_pieces(spec)]
    obj = sum(cell_total(c.atoms, c.mode, spec)[0] for c in cells)
    total = sum((cell_total(c.atoms, c.mode, spec)[1] for c in cells), CellCost())
    return Layout(cells, obj, total, "naive")


# ======================================================================================
# Reporting
# ======================================================================================
def per_function_costs(layout: Layout, spec: Spec) -> Dict[str, CellCost]:
    acc: Dict[str, CellCost] = {f.name: CellCost() for f in spec.functions}
    for c in layout.cells:
        for fi, cc in cell_cost_per_function(c.atoms, c.mode, spec).items():
            acc[spec.functions[fi].name] = acc[spec.functions[fi].name] + cc
    return acc


def fmt(x: float) -> str:
    if x == 0:
        return "0"
    if abs(x) >= 1000:
        return f"{x:,.0f}"
    return f"{x:.0f}"


def print_report(spec: Spec, best: Layout, naive: Layout, out=sys.stdout) -> None:
    g = spec.gas
    p = lambda *a: print(*a, file=out)
    p("=" * 78)
    p("PUBLIC STATE LAYOUT")
    p("=" * 78)
    p(f"fee weights: L2 x{g['FEE_PER_L2_GAS']}, DA x{g['FEE_PER_DA_GAS']}, private gate x{g['PRIVATE_GATE_WEIGHT']}")
    p(f"method: {best.method}")
    p(
        f"hashed mutable groups: {'ALLOWED (writes must be delayed/announced)' if g.get('ALLOW_HASHED_MUTABLE', 0) else 'disabled (default; see ALLOW_HASHED_MUTABLE)'}"
    )
    p()
    p(f"{'layout':10} {'weighted L2':>14} {'weighted DA':>12} {'weighted gates':>15} {'objective':>12}")
    for name, L in (("naive", naive), ("optimal", best)):
        p(f"{name:10} {fmt(L.total.l2):>14} {fmt(L.total.da):>12} {fmt(L.total.gates):>15} {fmt(L.objective):>12}")
    if naive.objective > 0:
        p(f"saving vs naive: {100 * (1 - best.objective / naive.objective):.1f}%")
    p()
    p("-" * 78)
    p("CELLS (optimal)")
    p("-" * 78)
    for i, c in enumerate(sorted(best.cells, key=lambda c: (c.atoms[0].scope, c.mode))):
        bits = sum(a.bits for a in c.atoms)
        nf = cell_fields(c.atoms, g)
        scope = c.atoms[0].scope or "top-level"
        p(f"[{i}] {c.mode:6} scope={scope} bits={bits} packed_fields={nf}")
        p(f"     members: {', '.join(c.members)}")
        p(f"     -> {MODE_HELP[c.mode]}")
    p()
    p("-" * 78)
    p("PER-FUNCTION COST (unweighted, attributable to public state)")
    p("gates = private proving work (UltraHonk); on a public row it is the enqueuing private")
    p("        caller's extra args-hashing for preimage fields")
    p("-" * 78)
    pf_best = per_function_costs(best, spec)
    pf_naive = per_function_costs(naive, spec)
    p(
        f"{'function':24} {'kind':11} {'weight':>8} | {'naive L2':>10} {'DA':>5} {'gates':>6} | {'optimal L2':>10} {'DA':>5} {'gates':>6}"
    )
    for f in spec.functions:
        a, b = pf_naive[f.name], pf_best[f.name]
        p(
            f"{f.name:24} {f.kind:11} {f.weight:>8.3g} | {fmt(a.l2):>10} {fmt(a.da):>5} {fmt(a.gates):>6} | {fmt(b.l2):>10} {fmt(b.da):>5} {fmt(b.gates):>6}"
        )
    p()
    p("Context: a public tx already pays PUBLIC_TX_L2_GAS_OVERHEAD = 540,000 L2 gas plus 20,000 per enqueued call,")
    p("so compare the savings above against ~560,000 of unavoidable L2 gas per public tx.")


def layout_to_json(layout: Layout, spec: Spec) -> dict:
    return {
        "method": layout.method,
        "objective": layout.objective,
        "weighted_total": {"l2": layout.total.l2, "da": layout.total.da, "gates": layout.total.gates},
        "cells": [
            {
                "mode": c.mode,
                "scope": c.atoms[0].scope,
                "members": c.members,
                "bits": sum(a.bits for a in c.atoms),
                "fields": cell_fields(c.atoms, spec.gas),
            }
            for c in layout.cells
        ],
        "per_function": {
            k: {"l2": v.l2, "da": v.da, "gates": v.gates} for k, v in per_function_costs(layout, spec).items()
        },
    }


def immutable_layout_signature(layout: Layout) -> str:
    parts = []
    for c in sorted(layout.cells, key=lambda c: (c.mode, c.members)):
        if all(a.immutable for a in c.atoms):
            parts.append(f"{c.mode}{{{','.join(c.members)}}}")
    return "  ".join(parts) or "(no immutable cells)"


def sweep_private_weight(raw: dict, weights: List[float], exact_limit: int, seed: int, out=sys.stdout) -> None:
    """Re-optimise at several PRIVATE_GATE_WEIGHT values and show where the constants' layout flips."""
    p = lambda *a: print(*a, file=out)
    p()
    p("-" * 78)
    p("SWEEP: fee-equivalent of one UltraHonk gate of private proving (L2-gas units)")
    p("-" * 78)
    p(f"{'weight':>8} {'objective':>16} {'wtd L2':>14} {'wtd gates':>12}  immutable cells")
    prev = None
    for w in weights:
        d = json.loads(json.dumps(raw))
        d.setdefault("gas", {})["PRIVATE_GATE_WEIGHT"] = w
        spec = load_spec(d)
        _MODE_CACHE.clear()
        L = optimise(spec, exact_limit=exact_limit, seed=seed)
        sig = immutable_layout_signature(L)
        flag = "  <- changed" if prev is not None and sig != prev else ""
        p(f"{w:>8g} {fmt(L.objective):>16} {fmt(L.total.l2):>14} {fmt(L.total.gates):>12}  {sig}{flag}")
        prev = sig
    p()
    p("Calibration hint: a 40-level tree read is ~3,100 gates and a whole private tx is ~0.5-2M gates.")
    p("Pick the weight at which that proving time matters to your users as much as the L2 gas,")
    p("then read the layout off this table.")


# ======================================================================================
# Example spec: a token-ish contract
# ======================================================================================
def example_spec() -> dict:
    return {
        "_comment": [
            "type: Noir type of the member (bool, u8..u128, i8..i64, Field, AztecAddress, EthAddress); or give bits / fields.",
            "mutability: 'mutable' (default) or 'immutable' (set once by the initializer, or never).",
            "scope: '' (default) for plain storage; name a Map or array to group its value's members (they cannot merge across scopes).",
            "functions: kind = public | private | initializer | utility; calls = expected relative call count; actor = key in 'actors'.",
            "actors: relative price sensitivity (retail users 1.0; an admin who cares little about fees 0.1; the deployer 0.01).",
            "gas: override any constant from DEFAULT_GAS, e.g. FEE_PER_DA_GAS, PRIVATE_GATE_WEIGHT, NULLIFIEREXISTS=0 for read_unsafe.",
            "gas.ALLOW_HASHED_MUTABLE=1 opts into hashed groups that can be rewritten; off by default because a write between a sender's anchor block and inclusion reverts their tx.",
        ],
        "actors": {"retail": 1.0, "admin": 0.1, "deployer": 0.01},
        "gas": {"FEE_PER_DA_GAS": 0.0, "PRIVATE_GATE_WEIGHT": 0.0},
        "variables": [
            {"name": "admin", "type": "AztecAddress"},
            {"name": "minter", "type": "AztecAddress"},
            {"name": "paused", "type": "bool"},
            {"name": "fee_bps", "type": "u16"},
            {"name": "total_supply", "type": "u128"},
            {"name": "max_supply", "type": "u128", "mutability": "immutable"},
            {"name": "decimals", "type": "u8", "mutability": "immutable"},
            {"name": "name", "type": "Field", "mutability": "immutable"},
            {"name": "symbol", "type": "Field", "mutability": "immutable"},
            {"name": "fee_recipient", "type": "AztecAddress"},
            {"name": "balances.value", "type": "u128", "scope": "balances"},
            {"name": "balances.locked_until", "type": "u64", "scope": "balances"},
            {"name": "balances.frozen", "type": "bool", "scope": "balances"},
        ],
        "functions": [
            {"name": "constructor", "kind": "initializer", "calls": 1, "actor": "deployer", "writes": ["*"]},
            {
                "name": "transfer_public",
                "kind": "public",
                "calls": 100000,
                "actor": "retail",
                "reads": ["paused", "fee_bps", "fee_recipient", "balances.frozen", "balances.locked_until"],
                "writes": ["balances.value"],
            },
            {
                "name": "mint_public",
                "kind": "public",
                "calls": 500,
                "actor": "admin",
                "reads": ["minter", "paused", "max_supply", "decimals"],
                "writes": ["total_supply", "balances.value"],
            },
            {
                "name": "burn_public",
                "kind": "public",
                "calls": 2000,
                "actor": "retail",
                "reads": ["paused"],
                "writes": ["total_supply", "balances.value"],
            },
            {
                "name": "set_fee",
                "kind": "public",
                "calls": 5,
                "actor": "admin",
                "reads": ["admin"],
                "writes": ["fee_bps", "fee_recipient"],
            },
            {
                "name": "set_paused",
                "kind": "public",
                "calls": 3,
                "actor": "admin",
                "reads": ["admin"],
                "writes": ["paused"],
            },
            {
                "name": "set_minter",
                "kind": "public",
                "calls": 2,
                "actor": "admin",
                "reads": ["admin"],
                "writes": ["minter"],
            },
            {
                "name": "freeze_account",
                "kind": "public",
                "calls": 20,
                "actor": "admin",
                "reads": ["admin"],
                "writes": ["balances.frozen"],
            },
            {
                "name": "lock_account",
                "kind": "public",
                "calls": 200,
                "actor": "retail",
                "reads": [],
                "writes": ["balances.locked_until"],
            },
            {
                "name": "private_metadata_check",
                "kind": "private",
                "calls": 50000,
                "actor": "retail",
                "reads": ["decimals", "name", "symbol", "max_supply"],
            },
        ],
    }


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec", nargs="?", help="JSON spec file")
    ap.add_argument("--example", action="store_true", help="print the example spec and exit")
    ap.add_argument("--json", metavar="OUT", help="also write the optimal and naive layouts as JSON")
    ap.add_argument("--exact-limit", type=int, default=13, help="max atoms per scope for the exact DP (default 13)")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--check-heuristic", action="store_true", help="also run the heuristic and compare with exact")
    ap.add_argument(
        "--sweep-private-weight",
        metavar="W1,W2,...",
        nargs="?",
        const="0,0.005,0.01,0.02,0.05,0.1,0.2,0.5,1",
        help="re-optimise at these PRIVATE_GATE_WEIGHT values and show where the layout of constants flips",
    )
    args = ap.parse_args(argv)

    if args.example:
        json.dump(example_spec(), sys.stdout, indent=2)
        print()
        return 0
    if not args.spec:
        ap.error("spec file required (or --example)")
    with open(args.spec) as fh:
        raw = json.load(fh)
    spec = load_spec(raw)

    best = optimise(spec, exact_limit=args.exact_limit, seed=args.seed)
    naive = naive_layout(spec)
    print_report(spec, best, naive)

    if args.sweep_private_weight:
        weights = [float(x) for x in args.sweep_private_weight.split(",")]
        sweep_private_weight(raw, weights, args.exact_limit, args.seed)
    if args.check_heuristic:
        _MODE_CACHE.clear()
        heur = optimise(spec, exact_limit=0, seed=args.seed)
        print()
        print(
            f"heuristic objective {fmt(heur.objective)} vs chosen {fmt(best.objective)} "
            f"({'match' if abs(heur.objective - best.objective) < 1e-6 else 'DIFFER'})"
        )
    if args.json:
        with open(args.json, "w") as fh:
            json.dump({"optimal": layout_to_json(best, spec), "naive": layout_to_json(naive, spec)}, fh, indent=2)
        print(f"\nwrote {args.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
