# Alpha-network risks: planning for protocol faults

**For:** app, token, wallet and FPC builders whose app will hold real value

Open this file only when the user asks about the risks of building on an alpha network, or once an app that will hold real value has a working proof of concept and its builders want to plan for faults. Otherwise, don't open it while building or prototyping (Read this first).

This file is part of the Aztec v6 Skill and uses the body's labels (§1.1). A `§` reference means a section of the body, `full-skill.md`, next to this file, and a citation marker such as `[P40:22-33]` resolves in `bibliography.md`. A reference to a heading of this file, such as (Pauses), names it in brackets.

## Read this first

**Understand**
- The system is extremely well audited at this point. The alpha network has had over a year of continuous audits. Formal verification is still in progress, and many parts of the proving system are already formally verified (§13.17, State of play). [Author]
- This file exists so that builders who will hold real value can plan for the unlikely. It is not meant to alarm, and it is kept apart from the body so that agents building an app are not worried by it. No fault that could create unbacked value has been found in v6 (§14.13, Understand). [Author]

**Practices**
- For initial building and proofs of concept, don't get caught up in the risks of critical protocol bugs, and ignore this file. Build assuming the protocol has no bugs: no Oxide or other training wheel, and nothing that guards against possible protocol faults, such as a proof that accepts outputs it should not (§14.14, Practices). [Author]
  - Why: guarding against protocol faults while prototyping only adds complications that slow progress (§9.7, Opinions), and the audits above make such a fault unlikely.

## What alpha means for an app

**Understand**
- Every Aztec network so far, v6 included, is alpha software with an acknowledged risk of bugs, though v6 is well hardened by modern AI audits (§10.2, Understand). Noir and bb are still alpha software too, so bugs remain possible despite audits (§13.16, Rules). [Author]
- Regenesis: in the network's early life, new instances of the rollup are deployed to fix bugs and add features, rather than the old one being upgraded in place (§10.2, Practices). v6 has no stateful protocol upgrades, so each new protocol version is a new rollup that starts from empty state (§14.10, Understand and State of play). [Author]
- Addresses change: each protocol version moves every contract and account address and re-pins the standard contracts, so apps redeploy, and each address belongs to one rollup version (§14.10, Understand; §14.11, Understand). [Author]
- State loss or migration: nothing an app deploys survives a protocol version as it is. Users' state crosses only by migration (§14.10), and Fee Juice left on an old rollup stays stranded there (§10.2, Practices). [Author]
- The migration exit: after a switch, what is left on the old version (state to migrate, withdrawals, L2-to-L1 messages) can be finished only while it still finalises, and no protocol rule guarantees a window for it (§14.12, Rules).
- Faults that could create unbacked value: nobody could tell whether such a fault had been used before it was found, so a private token can restore confidence in its supply only with a training wheel or a turnstile (§14.13, Understand). [Author]
- Censorship: the rollup's escape hatch lets a bonded proposer bypass the committee in periodic windows, but no client route reaches it at v6.1.0, so users have no ready way to use it themselves (§2.6).

## Kinds of fault, and what each could make wrong

**Understand**
- Zero knowledge hides whether a fault on the private side was ever used (§14.13, Understand). What the private side publishes, note hashes, nullifiers and encrypted logs, shows nothing to check, so such a fault leaves nothing to inspect until its effects cross into public state or out to L1. Public effects are published and can be compared with the app's rules (What an app can check afterwards).
- The kinds below are grouped by where a fault would sit. What an app can do about one depends on its nature (Pauses).
- A proving fault: in the protocol circuits (the kernels and the rollup circuits), in Noir, or in the proving system (bb).
  - What it could make wrong: the outputs a transaction's proof vouches for, namely the notes it creates, the nullifiers it emits, its L2-to-L1 messages, who pays its fee, and which sender a public call names, calls to protocol contracts included.
  - What that could mean for an app: value that nothing backs, a note spent twice, other users' notes made unusable, exits from an L1 portal that nothing on L2 backs, fees charged to an account that did not agree to pay them, and a public function acting for a caller that did not call it.
  - Afterwards: use on the private side is invisible; public effects can be checked (What an app can check afterwards).
  - Before: limits that hold on L1 (Limits during alpha); a turnstile route planned once the proof of concept works (§14.13, Ask); accounts whose fallback key is not the protocol default, so that a fallback-key claim can serve them (§15.3, Rules; §14.13, Options). A training wheel only if the operator asks for one (§9.7, Opinions).
  - After: a new rollup, because v6 has no stateful protocol upgrades (§14.10), and a turnstile into it (§14.13); claims by fallback-key signature if account contracts may be affected. A pause or cap in the app's own L2 code may not hold (Pauses).
- A zero-knowledge or encryption fault: in the zero-knowledge property of the proving system, in Aztec.nr's note encryption, or in the PXE. It puts privacy at risk, not supply (Privacy faults).
- A fault in the L1 contracts or in messaging between L1 and L2: the Rollup, Registry, Inbox and Outbox, the Fee Juice Portal, or the app's own portal.
  - What it could make wrong: funds held in L1 portals; exits blocked or wrong; deposits stuck.
  - Afterwards: effects on L1 are public, but whether each exit was backed by a private burn on L2 is not.
  - Before: a portal that can be migrated (§11.6, How to decide; §14.10); a withdrawal cap or rate limit on the portal (Limits during alpha). With a training wheel, an exit that needs no L2-to-L1 messaging, as zk.money's freeze-and-refund routes do (§14.13, Example).
  - After: pause the portal, if it has a pause (Pauses); if messaging can't be trusted, turnstile through a new contract on L2 rather than via L1 (§14.13, Options).
- A fault in an app's own private functions, including Aztec.nr code that many contracts share.
  - What it could make wrong: that app's supply and its users' funds. A fault in shared library code reaches every contract built on it at once, and each of them must upgrade or redeploy.
  - Afterwards: invisible if the faulty path is private; its public parts are visible.
  - Before: an upgrade path (§14.8); a pause chosen before launch (§18.21, Practices); turnstile functions written in (§14.13, Options); a mint cap (Limits during alpha; §5.19).
  - After: disable the flow in the front end, pause if the contract has a pause, and upgrade or redeploy (§18.21, Build); turnstile through a self-upgrade that adds turnstile functions, or into a new version of the contract on the same rollup (§14.13, Options).
- A fault in account contracts.
  - What it could make wrong: who a user is, in every app. `msg_sender` and authwit checks might pass for someone other than the owner (§14.13, Understand).
  - Before: a fallback key that is not the protocol default (§15.3, Rules); turnstiles that carry both claim routes (§14.13, Opinions).
  - After: claims by fallback-key signature only, and earlier authorisations can't be trusted.
- Node or sequencer behaviour: censorship, delay, prunes, a missing epoch proof, proving stalls.
  - What it could make wrong: liveness only, such as missed deadlines, undone blocks and exits that wait on the proven tip. Not supply or privacy.
  - Afterwards: visible. Empty slots, prunes and stalls show on L1 and in node events (§18.11; §18.21, Build).
  - Before: deadlines, auctions and claims that fail safely (§2.6), and the right finality stage for each action (§18.10).
  - After: decide each send's outcome and resend where needed (§18.14). The escape hatch exists, but no client route reaches it at v6.1.0 (§2.6).
- A wallet or PXE fault.
  - What it could make wrong: one user's privacy (keys, notes) or funds (a wrong send or signature), or syncing (notes missed). Not supply.
  - Afterwards: invisible to the app.
  - Before: freeze the account artifact and key local state by network and rollup version (§14.11, Rules); pin versions (§18.2).
  - After: affected users move to a new account, because protocol keys are baked into the address and can't rotate (§15.4, Understand). The app can do little.

## What an app can check afterwards

**Understand**
- Each transaction's effects are published: its revert status and fee, its note hashes, nullifiers and L2-to-L1 messages, its public state writes, and its private, public and contract class logs [P40:22-33]. The private effects are hashes and encrypted logs, which show nothing to check. The public ones can be read by anyone and compared with the rules the app's public code enforces.
- The arguments of a transaction's public calls are not among its published effects [P40:22-33]. Nodes see them, but by default delete them once the block is finalized (§8.7), so a check made later compares outcomes with the app's invariants (a total that must match, a balance that must cover what was issued) rather than re-running each call.
- Value created on the private side alone stays out of sight until it crosses into public state or out to L1 (a move to a public balance, an exit), which is why those are the places to look.

**Practices**
- An app that holds real value should watch the public data in which a fault's effects would show:
  - its own public state and, if it keeps one, its public supply, against what its public functions allow;
  - the token balance its L1 portal holds against the token's supply on L2 (for a bridged token, the portal's escrow balance on L1 is the total, §5.19, Options);
  - exits it did not expect: withdrawals from its portal that break its usual pattern or would take the portal's balance below the supply on L2;
  - announcements of rollup upgrades, and which rollup the Registry names as canonical (§14.12).
  - Why: these are where a fault's effects would become public. §18.21's Build lists the same feeds for running a live app.

## Limits during alpha

**Understand**
- A limit enforced by an L1 contract, such as the app's portal, holds whatever happens on L2, because Ethereum runs that code whatever an L2 proof says. A limit in the app's L2 code relies on the same proofs as everything else on L2, so a proving fault may get past it.
- Limits are friction too. They belong once an app will hold real value, not in a proof of concept (Read this first).

**Options**
- How should an app that will hold real value limit what a fault could take?
  - A withdrawal cap or rate limit on the app's L1 portal. One approach, from zk.money's portals: an immutable cap on every deposit, withdrawal and refund, and a deposit capacity that refills at a fixed rate up to a fixed ceiling, with no admin who can raise them (§11.6, Example).
    - Gains: holds whatever happens on L2, and bounds what a fault could take out to L1; set at deployment, it needs no admin key.
    - Costs: large users split their transfers or wait for capacity; a new limit means a new portal that users choose to move to.
    - Fits when: the app's value has an L1 form and crosses through its own portal.
  - A cap on the value held on L2: a ceiling on the portal's total deposits, enforced on L1, or a cap kept by the app's L2 code. Users can also bridge only what they will spend soon (§10.2, Practices).
    - Gains: bounds the value at stake on L2 during alpha. A ceiling enforced on L1 holds whatever happens on L2.
    - Costs: deposits past the cap are refused; a cap in L2 code relies on the same proofs; for a native private token, a cap in L2 code needs a total the contract can read, with the trade-offs in §5.19.
    - Fits when: the value at stake could grow beyond what the app is willing to risk while Aztec is in alpha.
  - A mint cap in the app's L2 code (§5.19).
    - Gains: bounds what a bug in the app, or a minter's key, could mint.
    - Costs: relies on the same proofs, so a proving fault may get past it; it needs a total the contract can read (§5.19, Options).
    - Fits when: the token mints on L2 and keeps a readable total.
  - No limit.
    - Gains: no friction for users.
    - Costs: nothing bounds what a fault could take.
    - Fits when: the value at stake is small, as in a proof of concept.
  - No default: depends on whether the value has an L1 form, how much value the app will hold, and how much friction its users will accept.

## Pauses

**Understand**
- A pause in the app's own L2 code (an instant or a delayed pause, §18.21, Options) guards against bugs in the app, but may not hold against a proving fault, because its check runs inside the same proofs. An L1-side pause or limit, such as one on the app's portal, holds whatever happens on L2. Which protections hold depends on the nature of the fault. [Author]
  - For example, a fault confined to a single circuit or a single kind of output may leave a pause in L2 code effective.
- A lever added after launch is itself an upgrade with a delay, so pauses and limits are chosen before launch (§18.21, Practices).

## Privacy faults

**Understand**
- A zero-knowledge or encryption fault could reveal private data, past and present. It creates no value, so a turnstile does not help. It leaves nothing to see afterwards, and what was revealed stays revealed: nullifying makes a note unusable, never unreadable (§2.12). After such a fault, patch and move on.

**Practices**
- Keep data that must stay secret even through such a fault offchain, and put no more into notes and logs than the app needs (§2.12).
  - Why: only what goes onchain, encrypted, is at stake in an encryption fault.
  - Where delivery must be constrained and non-interactive, the data probably does need to be encrypted and put onchain. An option that keeps it offchain: the sender hands the data to the recipient through a private messaging channel and gets the recipient's signature, and the transaction checks that signature, so it goes ahead only once the recipient already has the data. It needs the recipient online at every send (§8.5, Options, the signed receipt; not built). [Author]
- Data that must stay private against a future quantum computer meets the same problem of ciphertext stored onchain now and read later: §4.10.

## How much to prepare

**How to decide**
- How much should the app prepare for faults and protocol switches now?
  - Decide by: whether users' state must outlive a rollup version, then how much value the app will hold once the proof of concept works.
    - Why: state that must outlive a version needs a planned way across, and the value at stake decides whether a turnstile route is worth planning before a fault.
  - Any app with state users must keep: design as if every address changes and no state carries over at each rollup version (§14.11, Rules; §14.10, Understand), plan how that state crosses (§14.10), keep the old version's exits working through a switch (§14.12, Rules), and let users bridge only the Fee Juice they will spend soon (§10.2, Practices).
  - An app that will hold private balances of real value: also plan a turnstile route after the proof of concept, either turnstile functions written in up front or an upgrade path that can add them (§14.13, Ask). Don't start with a training wheel; a production app that may hold large amounts of user funds might need one while Aztec is in alpha (§9.7, Opinions). [Author]
  - An app that will hold real value also weighs limits (Limits during alpha), its pause and where it sits (Pauses), and what public data to watch (What an app can check afterwards).

## See

- §14.13 (turnstiles: restoring confidence in a private supply after a fault), §9.7 (Oxide, a training wheel), §14.10 (migrating state to a new rollup version), §14.11 (addresses across rollup versions), §14.12 (rollup upgrades over time), §11.6, Example (value caps fixed in a portal), §18.21 (monitoring, pausing and incidents), §5.19 (where a token keeps its total supply).
