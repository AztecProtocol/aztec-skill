# private-note-layout

Decides which private values should share one note, and which kind of note, so that the gas
and proving work end users pay is minimised. Sibling of `../public-state-layout-rig/`. The model
ships as `skills/aztec-v6/scripts/private_note_layout.py`; its long docstring and §5.27 of the
skill carry the cost primitives and the reasoning an AI should apply by hand where the model
stops. This folder keeps this README and an example output (`example_out.json`).

```sh
python3 skills/aztec-v6/scripts/private_note_layout.py --example > my_contract.json
python3 skills/aztec-v6/scripts/private_note_layout.py my_contract.json [--json out.json] [--check-heuristic]
```

## The three facts the search exploits

1. **Per-note cost is flat in size up to 8 packed fields.** The encrypted log is always 16
   fields and the note hash is one side effect. k values in k notes cost k times one note.
2. **One owner per note.** Only the owner's nullifier key can spend it. Values with different
   `owner` labels never share a note. Third parties can insert into a PrivateSet, not edit.
3. **Reading a PrivateMutable in a private function rewrites it** (nullify + recreate + log),
   so a read costs the same as a write. Reading a PrivateImmutable costs only a read request
   (no gas). Utility reads are free.

Per note, private-only tx, on-chain unconstrained log: create 11,700 L2 / 576 DA, nullify
16,000 / 32, rewrite 27,700 / 608. With a public part in the tx, note hash and nullifier about
double (19,275 and 30,800).

## Modes

| Mode | Storage | Private read | Private write | Init |
|---|---|---|---|---|
| `IMM` | `PrivateImmutable<Note>` | read request, no gas | never | init nullifier + note + log |
| `MUT` | `PrivateMutable<Note>` | nullify + recreate + log | same | init nullifier + note + log |
| `SET` | `PrivateSet<Note>` element | pop: nullifier | insert: note + log | n/a |
| `IMM_HASHED` / `MUT_HASHED` | a 1-field note holding `poseidon2(packed members)`; preimage delivered separately | as above + rehash | as above + rehash | extra logs for the preimage unless off-chain |

Hashed modes exist for groups wider than 8 fields. Hashing private data is sound because the
reader is the owner and can be handed the preimage off-chain.

## Spec

```json
{
  "actors": {"user": 1.0, "operator": 0.1},
  "scope_kinds": {"balances": "set"},
  "variables": [
    {"name": "sub.expiry", "type": "u32", "owner": "user"},
    {"name": "sub.referrer", "type": "AztecAddress", "owner": "user", "mutability": "immutable"},
    {"name": "bal.amount", "type": "u128", "owner": "user", "scope": "balances"}
  ],
  "functions": [
    {"name": "subscribe", "kind": "initializer", "calls": 1000, "actor": "user", "writes": ["sub.expiry", "sub.referrer"]},
    {"name": "renew", "kind": "private", "calls": 12000, "actor": "user", "reads": ["sub.expiry"], "writes": ["sub.expiry"]},
    {"name": "pay", "kind": "private", "calls": 50000, "actor": "user", "has_public": true,
     "reads": ["bal.amount"], "writes": ["bal.amount"], "delivery": "onchain_unconstrained"}
  ]
}
```

* `owner`: who holds the nullifier key. `scope`: the element type of a PrivateSet (declare it
  in `scope_kinds` as `"set"`), or `""` for `Owned<PrivateMutable>` / `PrivateImmutable` values.
* `kind`: `private`, `utility` (free), `initializer`. `has_public`: the tx also enqueues public
  calls. `delivery`: `onchain_unconstrained` (default), `offchain` (no log), `onchain_constrained`
  (log plus a sequence nullifier plus AES gates, which are not measured).
* Private costs are reported in UltraHonk gates (75 per Poseidon2 permutation, 4,026 for the
  owner address re-derivation inside a nullifier) and enter the objective at
  `PRIVATE_GATE_WEIGHT` (default 0).

## What it does not model

PrivateSet selection and filter gates (they scale with `limit`, not with notes found),
balance-set style accounting over many notes per owner, partial notes, the handshake on first
contact with a recipient, kernel reset variant steps, key-validation requests, note contention
between concurrent txs of one owner, and who else needs to *see* a value (use `deliver_to`).
