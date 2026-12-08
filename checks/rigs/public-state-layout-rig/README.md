# public-state-layout

Decides how to pack an Aztec contract's public state into slots, and where its constants
should live, so that weighted gas is minimised. The model ships as
`skills/aztec-v6/scripts/public_state_layout.py`, and §5.26 of the skill explains the trade-offs;
this folder holds the measurement scripts behind its constants (`measure_packing.py`,
`measure_gates.py`, `brillig_gas.py`) and an example output. The long docstring at the top of
`public_state_layout.py` is written for an AI helping someone build a contract: how to fill the spec, how to read the output, and
when to distrust it.

```sh
S=skills/aztec-v6/scripts/public_state_layout.py
python3 $S --example > my_contract.json   # start from the example
python3 $S my_contract.json               # optimise, print report
python3 $S my_contract.json --json out.json --check-heuristic
python3 $S my_contract.json --sweep-private-weight   # where do constants flip?
```

No dependencies beyond Python 3.10+.

## What it can and cannot decide

* **Packing sub-Field values into shared slots** is the real optimisation: which small
  mutable values share a Field depends on who writes what together and how often. This is
  weighted bin packing and the script solves it exactly.
* **Hashing mutable state is unsound** in public: calldata is fixed at the sender's anchor
  block, so a write between anchor and inclusion reverts every in-flight reader. It is off by
  default (`ALLOW_HASHED_MUTABLE`).
* **Constants** have three sound homes: `PublicImmutable<T>`, a hashed `PublicImmutable<Field>`
  with the preimage passed as calldata, or `immutables_hash`. Which is best depends on how often
  each constant is read from public versus private, and on how you value the sender's private
  proving time (gates) against L2 gas. `--sweep-private-weight` shows the layout at several
  exchange rates and marks where it flips.

## Modes

| Mode | Storage | Public read | Public write | Private read |
|---|---|---|---|---|
| `RAW_M` | `PublicMutable<S>`, members bit-packed into one Field by a hand-written `Packable` (N=1); or a whole struct with N>1 if its members are always accessed together | SLOAD per slot + unpack | SSTORE per slot + pack (+SLOAD + unpack first if only some members change) | not possible |
| `RAW_I` | `PublicImmutable<S>` (adds a WithHash slot and an init nullifier) | SLOAD per slot + NULLIFIEREXISTS + unpack | init only: SSTOREs + 1 extra SSTORE + EMITNULLIFIER | 40-level proof + hash(N) + kernel nullifier read request |
| `HASH_M` | `PublicMutable<Field>` = `poseidon2_hash(packed members)`; callers pass the preimage. **Off by default** | CALLDATACOPY + hash + 1 SLOAD + EQ + unpack | hash + 1 SSTORE + public log of the new preimage | not possible |
| `HASH_I` | `PublicImmutable<Field>` holding the hash | as above + NULLIFIEREXISTS | init only | 40-level proof + hash(1) + hash(N) + read request |
| `IMM` | the contract instance's `immutables_hash` (one per contract, top-level scope only) | GETCONTRACTINSTANCE + CALLDATACOPY + hash + EQ + unpack | never | address re-derivation (4,026 gates) + hash(N) |

Members in different `scope`s (a Map's value type, an array element type) never share a
cell, and `IMM` is only available at top level.

## Spec format

```json
{
  "actors":  {"retail": 1.0, "admin": 0.1, "deployer": 0.01},
  "gas":     {"FEE_PER_DA_GAS": 0.0, "PRIVATE_GATE_WEIGHT": 0.0},
  "variables": [
    {"name": "paused",   "type": "bool"},
    {"name": "decimals", "type": "u8",   "mutability": "immutable"},
    {"name": "admin",    "type": "AztecAddress"},
    {"name": "balances.value", "type": "u128", "scope": "balances"}
  ],
  "functions": [
    {"name": "constructor", "kind": "initializer", "actor": "deployer", "writes": ["*"]},
    {"name": "transfer", "kind": "public",  "calls": 100000, "actor": "retail",
     "reads": ["paused"], "writes": ["balances.value"]},
    {"name": "check",    "kind": "private", "calls": 50000,  "actor": "retail", "reads": ["decimals"]}
  ]
}
```

* `type` is the member's Noir type (bool, u8..u128, i8..i64, Field, AztecAddress, EthAddress,
  ContractClassId). Give `bits` or `fields` for anything else. A struct is listed as its members.
* A function's weight is `calls * actors[actor]`. Actor weights encode price sensitivity.
* `kind`: `public`, `private` (historical reads only; may only read immutables), `initializer`,
  `utility` (free).
* `gas` overrides any constant in `DEFAULT_GAS`. Useful knobs: `FEE_PER_DA_GAS` (the v6
  sequencer currently prices DA at 0), `PRIVATE_GATE_WEIGHT` (fee-equivalent of one UltraHonk
  gate; 0 means report only), `NULLIFIEREXISTS` (set 0 to model `read_unsafe`),
  `GATES_NULLIFIER_READ_REQUEST` (default 0; set ~3136 to charge the kernel-side verification of
  `PublicImmutable.read`'s nullifier read request as if it were marginal),
  `ALLOW_HASHED_MUTABLE`.

## Where the numbers come from

Opcode and side-effect gas: `constants.nr` on aztec-packages `v6`.

Pack/unpack arithmetic (L2 gas) was **measured**, not estimated: `measure_packing.py` generates
hand-packed `Packable`-style `pack`/`unpack` bodies for 14 type combinations, compiles each with
nargo, and prices the Brillig listing with `brillig_gas.py` using the v6 table including the
relative-addressing surcharge. Results are in `measurements/packing.json`. Linear fits used by
the model (multi-member cells; max error about 35 gas):

| Route | Unpack | Pack |
|---|---|---|
| one u128 (total <= 128 bits) | 300 per member + 170 | 230 per member + 180 |
| two u128 halves via one FDIV (129..253 bits) | 304 per member + 123 | 245 per member + 42 |
| one Field per member (what `derive(Packable)` emits) | 226 per member + 65 | 81 per member + 315 |
| one member alone in a slot | 450 | 375 |

Why so high: the compiler wraps every shift in an overflow check (SET + LT + JUMPI), turns
`& mask` into two CASTs, and every `sp[]` operand costs 3 extra. Still, unpacking four members
costs about one SLOAD, and packing them about 1/30 of an SSTORE.

Private-side gate counts were **measured** with `measure_gates.py` (nargo 1.0.0-beta.22, bb
5.0.0-nightly.20260710, protocol_types v5.0.1 whose address preimage already includes
`immutables_hash`); results in `measurements/gates.json`:

| Operation | UltraHonk gates |
|---|---|
| `poseidon2_hash` of 1..3 fields / 4..6 / 9 | 75 / 150 / 226 |
| `root_from_sibling_path`, 40 levels | 3,136 |
| `ContractInstance::to_address` (what `get_contract_instance` costs) | 4,026 |
| address check + `poseidon2_hash` of a 3-field preimage | 4,100 |

So in private, a `PublicImmutable` read (3,136 + 75 gates) is cheaper than an `immutables_hash`
read (about 4,100). `PublicImmutable.read` also pushes an initialization-nullifier read request
that the kernel's reset circuit verifies with a 40-level path. That circuit comes in size
variants (every dimension at 4, 8, 16, 32 or 64, plus a payment-shaped one) and the PXE picks
the smallest that fits, so one more request costs nothing until it pushes the tx into the next
variant. `GATES_NULLIFIER_READ_REQUEST` defaults to 0 for that typical case; set it to ~3,136 to
charge one path per request. `immutables_hash` keeps its deployment advantage (zero writes) only.

Toolchain gap: aztec-node pins noir 1.0.0-rc.3; the measurements used 1.0.0-beta.22 because the
pinned release was not available when measured. Codegen is the same family; re-run both
scripts on the pinned toolchain to refresh the constants.

## Measuring your own `Packable`

```sh
# put the impl in `unconstrained fn main(fields: [Field; 1]) -> pub S` of a bin package, then
nargo compile --print-acir 2>&1 | python3 brillig_gas.py -v
```

## Algorithm

1. Members with identical access signatures (same scope, mutability, readers, writers) are
   merged into *atoms* up to 253 bits. This never hurts.
2. Within each scope the problem is set partitioning with additive block costs. For up to
   `--exact-limit` atoms (default 13) it is solved exactly by a subset DP in O(3^n), with a flag
   for the single `IMM` cell. Larger scopes use greedy merging plus local search with restarts
   (`--check-heuristic` compares the two).
3. The report shows naive (one slot per variable) versus optimal, per function and in total.

The general problem is NP-hard (bin packing is the special case of one function reading
everything), but real contracts have few distinct access signatures, so the exact DP is enough.
