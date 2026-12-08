---
name: aztec-v6
description: "Use when designing, building, reviewing, or debugging applications on Aztec v6, in any v6.x release: Aztec.nr contracts, private or public state, notes and nullifiers, authwits, account contracts, fee-payment contracts, the PXE, TXE tests, aztec.js, wallets, L1 portals and bridges, or bringing a Noir circuit into Aztec. Use even when the request only names an Aztec package or error. Provides design questions, decision guidance, privacy trade-offs, build practices, known bad designs, and self-review paths for app, wallet, FPC, and library builders. Not for work that targets another Aztec major version, standalone Noir work, general zero-knowledge theory, other chains, or operating sequencer and prover infrastructure."
---

# Build on Aztec v6

This skill helps you help a developer design, build, review or debug a privacy-preserving app, wallet, fee-payment contract (FPC) or library on Aztec v6. It holds what the reference docs do not: which design to choose and why, what each choice leaks, which designs fail, and how to check the result. In this skill "the user" is the developer you work with; the people who later use their app are its end users. It targets Aztec v6, which is every v6.x release (v6.0.0, v6.1.0 and later v6 releases); a feature added since v6.0.0 is labelled with where it is, and one only on aztec-node's main branch is not part of v6 yet (§1.1).

You MUST read the whole of this file before following any pointer into `references/`, because its rules apply to every task and its task table lists every section a task needs, so reading only the first part that matches misses rules that change the answer.

For any design, follow the design cycle in §1.5. That includes a design taken from a paper, another chain or a traditional finance product: start from what it must achieve and keep private, never from its machinery. The cycle lists every piece of state, function and message with who may see it, who may edit it and who must be told of it; walks the decision graphs for each; and repeats until a round changes nothing, and again whenever a requirement changes, because the choices interact.

## How the skill is laid out

Paths are relative to this skill's directory.

- `SKILL.md`: this page.
- `references/full-skill.md`: the skill body, over 3 MB. Never read it whole; read only the line ranges you need.
- `references/CONTENTS.md`: every section, subsection and decision-graph node, with its link and line range.
- `references/bibliography.md`: one line per external source, with its pinned URL.
- `references/alpha-network-risks.md`: planning for protocol faults on the alpha network. Open it only when the user asks about the risks of building on an alpha network, or once an app that will hold real value has a working proof of concept; until then, never open it while building a proof of concept: build assuming the protocol has no bugs (§14.14).
- `scripts/`: three small Python scripts (see Scripts).

## How to find things

- For any question, first grep `references/CONTENTS.md` for the topic (`grep -i 'finality' references/CONTENTS.md`), then the glossary entry names (pattern below), and read the subsection they give. Never conclude the skill lacks something from a grep of the body for the question's ordinary words, because common words often mean something else here ("subscription" is a payment pattern, not watching the chain).
- For an exact error message or an exact code name (a function, type, attribute or CLI flag), also grep the body, because most are explained where they occur, with no heading or glossary entry of their own: `grep -nF 'Unknown auth witness' references/full-skill.md`. Then read the subsection around each hit.
- Wherever `§` appears in the skill, including the bibliography, it means a section of the body, `references/full-skill.md`: `§5` is section 5 and `§5.4` is subsection 5.4. It never refers to another document's sections. Get a subsection's line range with `grep '\[§5\.4 ' references/CONTENTS.md`, then read only those lines with `sed -n 'START,ENDp' references/full-skill.md`. Grep CONTENTS.md for the entry you need rather than reading it, because it is about 45 KB.
- To search by topic, list the headings: `grep -n '^## \|^### ' references/full-skill.md`. If a range looks wrong, find the heading directly: `grep -n '^### 5.4 ' references/full-skill.md`.
- To look up a term, grep the glossary (Appendix A); this pattern also matches the aliases in an entry's brackets: `grep -in '^- \*\*[^*]*anchor block' references/full-skill.md`. Do it for each of a request's own terms too (a paper's, another chain's, a market's, such as "callback" or "dark pool"). Entries end with the sections to read, best first; terms in the body are not linked to them.
- To collect the anti-patterns that bear on a design, grep the one-line Tempting entries for its words: `grep -n '^- Tempting:.*tree' references/full-skill.md`. Each links the Rule or Opinion that covers it.
- A citation such as `[P4:188-195]` means lines 188 to 195 of bibliography entry P4. `grep '^- P4 ' references/bibliography.md` gives its pinned URL; append `#L188-L195`. Follow a citation to check a claim or to learn more than the text gives; the text beside it already states the fact it backs. The pin is what the claim was checked against; live pages may have changed since.

## How to read the body

- Every subsection opens with a **For** line: app, wallet, FPC or library builders, or all. Skip subsections that are not for your user's build.
- Bullets sit under labels, in this order: **Understand** (the key facts), **State of play** (for topics shaped by history or known to need change: how it got here, tech debt, what better looks like, hard problems, research), **Rules** (firm lines: breaking one breaks something), **Practices** (what to do by default; breaking one costs time, gas or rework), **Opinions** (judgements others may dispute; "Tentative opinion:" is weakly held), **Watch out** (catches, and every tempting pattern in one line), **Ask** (questions for the user; each says what each answer leads to), **How to decide** (a real choice and what settles it), **Options** (every viable design, each group ending with a **Default** and its basis, or "No default: depends on …"), **Leaks** (what each choice reveals, and to whom), **Example**, **Gaps in v6** (Protocol and Non-protocol, with workarounds), **Build**, **Test** and **See** (mechanics, checks, sources). §1.1 defines each label and how much weight to give it.
- A topic's content is split across its subsection's labels on purpose, so each kind of point has a fixed place and its own weight. After a search hit, go up to the subsection's heading: you MUST search its other labels for related points and MUST consider reading them, skipping only labels you judge irrelevant to the question (§1.1). You need not read the whole subsection. Why: one label, or one hit, is rarely the whole answer, because a Rule, Opinion or Watch out a few lines away often changes it.
- You MUST consider following the § links, See lines, graph links and bibliography citations that bear on the question; nothing in this skill discourages following them. Why: they are placed deliberately to carry the related Rules, trade-offs and mechanics that the passage you are reading leaves to their home.
- Pointers come in two strengths. An ordinary pointer (a § reference, See line, graph link or citation) is one you must consider following, as the bullet above says. A mandatory pointer always has the form "When you <situation>, you MUST read §x.y "<title>" in full": when its situation applies, read that whole subsection, every label (where it names one label, such as §19.4's Build, all of that label), before you design or write that part; for a decision graph, "in full" means its How to use it and every node on your path. Why: they mark the few places where skipping a section, or reading only part of it, has led builders to ship a leak or a design that fails, so they are kept rare, and each says why it is mandatory.
- Sub-bullets: `Why:` gives the reason, `Background:` says where a trap or temptation comes from, and `Example:`, `Fits when:`, `Leaks:` and `Ways:` (the ways to meet one Rule or Practice) do what they say. An option marked "not reviewed by anyone yet; may be weak" has no human or established project behind it.
- A bullet whose first line ends `[Author]` gives the lead author's own design work, experience or view. Weigh it as first-hand; where it is an opinion, the bullet says so (under Opinions, or as an Opinion or Default). The tag names where a point comes from and never changes its label: an `[Author]` Rule is still a Rule, so present it as what the build must do, not as one person's view.
- The decision graphs (§5.4 for state, §8.2 for private logs) each open with "How to use it", which explains how to read a node: read that first. Walking them is a Rule for every task (below).

## Rules for every task

- Privacy beats public cost and client proving time. Weigh cost against proving time only for data that is already public.
- Never make something public just because it was asked for: first check whether it can be done privately, and if it can, explain the trade-off and propose the private design (§1.3).
- Never build or ship a private send to another address (a note, event or token transfer), or a constrained send to your own account (a token's change note), that triggers the recipient-revealing registry handshake, because it reveals the recipient, and with no `via_*` route in the contract and no wallet hook the PXE uses it by default for first contact (§8.10, Rules; routes: §8.4, Build, and §8.10, How to decide).
- Grill the user about their app (§2, starting with §2.1) before you design it or write contracts, because the answers set the contract's shape; then design through the cycle in §1.5. Ask in the app's terms, not Aztec's. Facts are your job; decisions are the user's. Scaffolding an empty workspace is fine.
- When designing or planning, walk the decision graphs; never choose a state variable or delivery rail from prose or memory: §5.4 for each piece of state, from its node "Decompose first", and §8.2 for each message, event and log, answering each node's question (each graph's "How to use it"); record the path (node, answer, leaf) and include it in the plan you give the user (§1.5, step 4). Why: the graphs ask the questions that decide each state variable and delivery rail, and carry the options the next rule weighs.
- When designing or planning, use the skill to consider several approaches and designs for each significant decision before choosing one, rather than taking the first that comes to mind; the first may still be chosen if it proves best once the others are weighed (§1.5, step 6). Then tell the user the trade-offs in their app's terms, not Aztec's: what each viable option means for their end users, privacy, cost, trust and operations, which you chose and why, and what each option set aside would have given (§1.5, step 6; §2.1, Practices). Why: looking at the alternatives through the graphs, Options and How to decide brings up patterns that may be better, and more of the skill's Opinions, Practices, Rules and trade-offs, before an approach is fixed too early; and the user decides from what a choice means for their app, so a trade-off never put to them in those terms is one they find only after the build.
- Read these in full when their situation arises (mandatory pointers: How to read the body). Why: in each, the line that decides the design sits in that section, and builders who skipped it or read only part of it shipped the mistake it prevents.
  - When you write or review Aztec code, you MUST read §22.1 "Common hallucinations, checked on v6" in full, because agents repeat those errors with confidence. Before relying on a docs page, read the §22.2 group for its topic.
  - When you plan or write a private send to another address (a note, event or token transfer), you MUST read §8.10 "Finding the message: tags, handshakes and the HandshakeRegistry" in full.
  - When you write or run tests, or start a local network, you MUST read §19.4 "Toolchain: installing, pinning and compiling", Build, and §20.1 "Testing contracts: TXE and Noir tests" in full.
  - When the app's users may start with nothing on Aztec (a new account, no Fee Juice, or only the app's own token), you MUST read §10.1 "Start here: choosing how users pay fees" in full.
  - When you build a front end, you MUST read §18.4 "Building, bundling and hosting the front end" and §20.7 "Testing with wallets" in full; when it connects to an external wallet, you MUST also read §18.6 "Connecting an app to an external wallet" in full.
  - When the app restricts who may hold or move a token (allowlists, denylists, freezes, compliance), you MUST read §5.16 "Allowlists, denylists and freezing users checked in private: the listing race" in full, and put the freeze-or-take question to the user (§2.7).
  - When you deploy a contract that has only private functions, you MUST read §14.3 "Private-function-only contracts" in full.
  - When users must keep their state after losing their devices, you MUST read §8.14 "Resilience and rediscovery (the laptop-in-the-ocean test)" in full.
- Before reporting a review finding, check §23.2, because those items look wrong but are not.
- Where old examples, training data or docs disagree with v6 source, v6 source wins.
- Keep the inner loop to checks that take seconds: `aztec-nargo check`, TXE tests with `test:logic`, and a `build:dev` artifact for local demos, saved as project scripts before the first contract (§19.4, Build steps 5 to 8; §19.1, Build). Run long-lived processes (the local network, a TXE, anvil, a container, the app's dev server) and slow jobs (a real `aztec compile`, constrained or end-to-end tests, proofs, demos) in the background with a log file and a way to stop them, never in the foreground, so nothing waits on them and you can check or stop them at any time (§19.1, Practices). Turn on real proving, the full compile and constrained tests only as the app matures or the user asks, behind a switch the everyday loop leaves off (§19.1, Practices and Build; §19.4, Build); a one-off early background spike of a step the local network fakes is not that (§1.4, step 8).
- When a design needs a method Aztec.nr lacks but the primitives under it exist, write the method in your own code instead of dropping the design, once the skill's Rules confirm the read or write is valid (§5.1, Practices).

## Start a task

Find every row that matches the task, not only the first, and read their sections first, in the order given; a new app usually also needs the rows for keys and recovery, the front end and wallet connection (or an embedded wallet), fees and tests, and bridging if it touches L1; take also the row for the kind of app (tokens, payments, payroll, trading, compliance, voting, games, lending, privacy pools), and check §5.5's worked examples for one like it. Then consider following each subsection's § references, See lines and graph links that bear on the task (How to read the body). If no row fits, use the last row.

| Task | Read, in order |
|---|---|
| Building a new app from a prompt | §1.2 (App builders), §1.5, §2, §3.1, §4.1, §4.2, §5.4 per piece of state, §8.2 per message, §10.1 for who pays each user's fees in production (first transaction included), §1.4 for the build order, §23.3-§23.7 |
| Planning or ideating a project before building | §1.5, §2, §1.3, §5.4 per piece of state, §8.2 per message, §1.4 |
| Building on Aztec a design from a paper, another chain's protocol or a traditional finance product (porting a protocol or a Solidity contract, implementing a paper) | §1.5, §2, §3.7 for an Ethereum (Solidity) contract, §3.9 for privacy protocols or §3.8 for circuits, §4.1, §5.4 per piece of state, §8.2 per message, §22, §23.5 |
| Explaining what Aztec can and cannot do, or deciding whether to build on it | §3.1, §4.1, §3.7, §11.1, §6.1, §14.14 |
| Setting up a new project and toolchain | §19.4, §19.6, §18.2, §19.3, §19.1 |
| Building a wallet | §1.2 (Wallet builders), §17.1 (what every wallet must do), §16.9, §17, §16.1, §15, §4.7-§4.9, §8.14, §10.2, §10.5, §10.6, §13.16, §13.17 |
| Building an app that embeds its own wallet (the app creates and holds the user's account, as with `EmbeddedWallet`) | §16.11 (Rules and Watch out: the app is then a wallet and owns the wallet Rules), §17.1, §18.8, §10.1, §10.6, §4.7-§4.9, §15.5, §15.6, §8.14, §18.10, §18.4; §18.19 to show public state before the wallet starts |
| Choosing how users pay fees, paying in another token such as USDC, or sponsoring users' fees (an app paying for them) | §10.1, §10.3, §10.5, §10.9; §10.2 when the Fee Juice comes from Ethereum (a fund topped up from L1, a user arriving with ETH only); §10.4 and §10.8 when replacing aztec-node's SponsoredFPC with a sponsor that limits whom it pays |
| Building or running an FPC | §1.2 (FPC builders), §10.1, §10.6, §10.7, §10.8 |
| Building a library or Noir crate for other developers | §1.2 (Library builders), §19.11, §21.1, §21.3, §13.12, §14.9 |
| Choosing the state variable type for each piece of state in your contract | §5.3, §5.4 per piece of state, the leaf's subsection; §5.5 for worked examples |
| Checking what the user's contract or app reveals, and to whom | §4.1-§4.9, §23.5; §4.10 if data must stay private against a future quantum computer; §16.11 and §17.1 if the app embeds a wallet |
| Writing a custom note type | §5.6, §5.27, §5.28, §14.9 |
| Writing a custom state variable | §5.1, §5.6, §5.28, §5.29, §14.9 |
| Building a token, NFT or vault: forking aztec-standards or designing your own | §7.7, §5.5, §7.10, §9.3, §9.6, §14.9 |
| Deadlines, start or end times, waiting periods, vesting or any other rule checked against time | §5.12 |
| Sending a note, event or message | §8.1, §8.2 per message, the leaf's subsection, §8.12 |
| Calling or composing with other contracts | §9.2, §9.4, §7.1, §7.2, §9.3, §9.1, §9.6, §9.8 |
| Working with authwits, re-entrancy or account key storage | §7.1, §9.3, §16.4, then §7.11 (Build, "When the owner's account key can rotate") for authorisation by offchain proof |
| Payments: payment links, payment requests, pulls (pulling funds, transferFrom), escrow, swaps, subscriptions and direct debits | §7.5, then the flow's own subsection: §7.9 for escrow, §7.12 for swaps, §7.13 for subscriptions and direct debits, §7.8 and §7.11 for pulls, §7.10 for claimable notes, §7.6 for being paid without publishing an address; §8.9 for payment links and QR codes; §5.12 for every deadline, timeout, refund window or expiry; §10.1 and §10.5 when the payee may be new to Aztec |
| Payroll and batch payouts: an organisation paying many people from a treasury (salaries, grants, rewards), with accountants or authorities checking | §7.5; §2.3 (how long the data must stay private) and §4.10 if for years; §8.15 for an accountant's or authority's view; §8.1 and §8.2 for the payer's own record of what it sent; §8.14 for restoring after a lost device; §9.3 and §13.5 for the per-transaction limits a run that pays many people meets; §16.6 and §7.3 for the key that spends the organisation's money; §11.4 and §11.2 for cashing out to Ethereum; §18.22 for accounting tools |
| Trading: order books, dark pools, requests for quote (RFQs), batch swaps, and reporting trades to a regulator | §7.12 (Ask, How to decide), §6.1, §8.5 and §8.15 for a regulator's copy |
| Handling credentials, allowlists, denylists, freezing users or other compliance controls (a regulated stablecoin or security token) | §2.6 and §2.7 (the powers the issuer keeps, who may change who holds them, freezing or taking value), §5.16, §5.17, §5.13 for list roots and role changes that must be delayed and public, §7.4, §8.15 for an auditor's or regulator's view, §21.2; §7.7 for the token itself; §2.15 and §10.1 for who pays fees when users hold only the token |
| Voting, polls and petitions (one vote per person, hidden ballots, weights, a public tally or count) | §5.5 (Vote), §5.10 for one vote per person, §5.16 for eligibility, §5.23 for weights from a snapshot, §5.19 for the tally, §5.12 for the deadline, §4.1 and §4.7 for what casting a vote reveals, §6.1 if no one may see single ballots, §18.19 to show a live count without a wallet |
| Games, sealed-bid auctions and anything with hidden moves revealed later (randomness, commit-reveal, turns) | §5.5 (Sealed-bid auction, Turn-based game), §5.20, §5.12 for turn and reveal deadlines, §2.5 for a player who walks away, §7.9 for stakes, pots and refunds, §6.1 for a deck or bids nobody may know |
| A lending market, AMM or other DeFi held on Aztec (positions, liquidations, prices) | §5.5 (Lending market), §4.4, §5.6 (Rules: keepers), §5.25 for price feeds, §6.3, §13.1; §7.12 (Understand: a private AMM, routed) for an AMM; §11.5 for L1 liquidity |
| Moderation, reputation, bans or penalties a user would rather ignore, including for anonymous users | §2.3 (the consequence Ask), §5.4 per piece of state, §5.16 if the user can be named, else §8.15 (Options, forced acknowledgement) |
| Working on keys, accounts or recovery | §15.1, §15.3, §15.5, §15.6, §8.14 (what must be backed up besides the seed), §16.1, §16.3, §15.7; §18.8 for an app's login and onboarding |
| Designing a custom account contract: multisig, hardware or remote signer, policy keys, per-interaction accounts | §16.1, §16.3, §16.4-§16.8 |
| Bridging tokens between L1 and Aztec through a portal, including deposits from a user's Ethereum wallet (MetaMask) | §11.1, §11.2 (with its Leaks), §11.4 for keeping the user's Ethereum address out of each crossing, §18.6, §11.6; §10.1 and §10.5 for the first fee of a user who arrives holding nothing on Aztec; §9.8 for a token that already has a bridge, such as USDC; §14.4 for a bridge with no central deployer |
| Privacy pools and screened funds: money that carries a label or an association-set approval (Privacy Pools, ASP-screened deposits), moved into Aztec or kept there | §3.9, §5.16 (labels and freshness), §5.17, §11.8 for roots that come from Ethereum, §11.4 and §11.2 (Leaks) for who sends each crossing's Ethereum transaction, §11.1, §11.6 |
| Building with Oxide or on zk.money's rails (the request names either), including a bridge whose withdrawals an enclave co-signs | §9.7 (Opinions and Ask first, then Understand and Rules), §11.6 for a new portal, §11.4 for exits |
| Private DeFi with Ethereum L1 liquidity (a swap, lending, borrowing or an Aave deposit on L1, with the result back on Aztec), or faster exits | §11.5, §11.4, §11.3, §11.6, §5.11 |
| Bringing an existing Noir circuit into an Aztec app | §12.1 (How to decide), §3.8, §13.15, §13.17 |
| Verifying, in a contract, a proof made elsewhere (UltraHonk, Groth16, aggregated) | §12.1, §12.2, §13.15, §13.17 |
| Proving Aztec state to an offchain verifier, or building a tax, accounting or audit tool | §11.7, §18.22, §18.19, §18.13, §8.15, §12.2, §4.1 |
| Designing for several parties acting on one hidden state | §6.1, §6.2, §5.7 |
| Building the front end, wallet connection or transaction flow | §18.1, §18.4, §18.5, §18.6, §18.7, §18.8, §18.9, §18.10, §18.13, §20.7; §16.11 if the app embeds a wallet |
| Building a backend, relayer, indexer or bot | §18.20, §18.19, §18.13, §18.10, §11.4, §7.3, §2.5 |
| Watching for a transaction, nullifier, event, log or state change (polling, subscribing to changes, catching up after time offline) | §18.13, §18.10, §8.12 |
| Estimating a fee | §10.10, then `scripts/fee_estimate.py` |
| Cutting proving time, gas or circuit size | §13.6 (measure first), §13.1, §13.8, §13.14 and §5.26 for public gas (storage writes and packing), §13.17 |
| Writing tests, including several users or parties together, each with its own wallet, PXE or UI, on one machine and one local network | §19.1 (the dev loop), §20.1, §20.2-§20.7; for several parties, §20.4 first and §1.5 (step 3's table, per party) |
| Deploying or upgrading a contract | §14.1, §14.5, §14.7, §14.8, §14.9; §18.16 for the network's node URL, chain id and rollup version; §20.6 for test funds, or §10.2 for the deployer's Fee Juice; §14.4 to need no central deployer |
| Publishing the app: going live on testnet or mainnet, CI, hosting the front end, releases | §20.3 (Practices: going live, and the checks before the first mainnet deploy), §18.16, §20.6, §19.2, §14.7, §14.2, §18.4, §14.14, then §18.21 for running it live |
| Migrating state or users across rollup versions | §14.10, §14.11, §14.12, §14.13 |
| Restoring confidence in a private token's supply after a fault (turnstiles, training wheels) | §14.13, §9.7 |
| Debugging a compile error, failing test or odd behaviour | grep `references/full-skill.md` for the error's exact words and any code names in it (How to find things); §19.8, §22.1, the §22.2 group (read that page's group first if the code came from a docs page or tutorial), §19.7, §20.1, §20.2 (a repair must not weaken what it repairs); for a transaction that failed, reverted or timed out on a live network, §18.13 (Receipts) and §18.14 |
| Updating or upgrading code, a tutorial or an example written for a pre-v6 Aztec version (the 5.x line is deprecated) to v6 | §22.1, §19.3 (See: the migration notes for your version range), §3.2 (Watch out), §18.2, §19.8; §14.10 only if live state must move to a new rollup |
| Reviewing an existing app, wallet, FPC or library against the skill | §23.1, §23.2, §23.3-§23.7, and the State of play of every topic it touches (such as §7.1); then, for a wallet, §17.1 (the wallet checklist) and the homes its lines point to (for an app that embeds a wallet, §16.11 first), §10 for an FPC, §21 for a library; §23.8 and §23.9 only when asked |
| Looking up what a term means | Appendix A, then §3 |
| Answering a question about Aztec or building on it | grep `references/CONTENTS.md` for the topic and read that subsection (How to find things); if no heading names the topic, grep the glossary (Appendix A), whose entries end with the sections to read, best first |

## Scripts

Each script models only what its help text says, so read its reported limits before relying on a result.

- `python3 scripts/fee_estimate.py --gas L2[:DA]`: a fee in mana, Fee Juice and US dollars from live public data; needs network access (§10.10).
- `python3 scripts/private_note_layout.py --example`, then run it on your edited spec: compares how private values share notes (§5.27).
- `python3 scripts/public_state_layout.py --example`, then run it on your edited spec: compares public-state packing (§5.26).

## Problems with the skill

Record each problem when you meet it, with versions and the exact error, and report it as §24.2 says.

To change or correct this skill, use the `aztec-v6-maintainer` skill, `skills/aztec-v6-maintainer/SKILL.md` in this skill's GitHub repository, https://github.com/AztecProtocol/aztec-skill (in a clone, agents that read `.claude/skills/` or `.agents/skills/` find it there automatically), and send the change to that repository as an issue or pull request. Open the `aztec-v6-maintainer` skill only when changing this skill, never while building, because nothing in it helps you build.
