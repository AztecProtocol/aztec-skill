# B. Labels, reasons and bad designs

Contents: Sorting a point; Wording beyond §1.1; Reasons; Bad and tempting designs; State of play; Worked examples.

The body's §1.1 defines every label, its order and its wording for readers. This file adds only what a writer needs on top.

## Sorting a point

First check who backs it (`C-sources.md`). Then ask these in order and stop at the first yes:

1. A fact, with no instruction? **Understand**. A fact about how to call or wire something is **Build**.
2. A mechanic or step with no real choice? **Build**. A pointer is **See**; a check is **Test**.
3. Does it compare whole designs, or pick one? **Options** (the pick is the Default, if it has a basis). Never restate a Default as a Practice or Opinion elsewhere.
4. A surprise about a tool, library, doc, version, or today's behaviour of an ecosystem contract? **Watch out**, even when ignoring it makes a call fail.
   - Why: the fix is to know the fact, not to change the design.
5. An instruction about the app's own design whose neglect breaks something (it fails or reverts, loses or locks funds, reveals what the user's privacy answers say must stay hidden, or breaks a property the design relies on)? **Rules**. If it breaks only in some designs, name the condition. If it depends on the privacy answers, end it "unless the privacy answers allow revealing X".
6. Is the cost of ignoring it measurable (time, gas, proving, round trips, rework, privacy-set size), and would most experienced builders agree? **Practices**.
7. Does it weigh values, predict, or prefer a style where reasonable builders differ? **Opinions**.

## Wording beyond §1.1

- Keep Rules one flat list, with no lead-in lines splitting it. A rule of thumb with known exceptions is a Practice or a strongly held Opinion, not a Rule.
- "Tentative opinion:" only where the maintainers left the call open, or for an unvetted idea with its caveat (`C-sources.md`).
- When one Rule or Practice can be met several ways, list them as `Ways:` sub-bullets, each with its `Fits when:`. They become Options only when they are whole designs that differ on the §1.3 dimensions.
- A point that applies to one option names it first ("With an escrow account contract with shared keys, …"). A leak of one option goes under it as a `Leaks:` sub-bullet.
- Gaps in v6 are sorted by component into Protocol and Non-protocol (§1.1 lists which is which); how a gap would be fixed is only a tie-breaker.

## Reasons

- **Why:** look for the reason in this order: the skill's existing sourced text and recorded rulings, then pinned v6 source. If nothing supports a reason or a fact, leave that reason or fact out or raise it in an issue. This never removes a real temptation or trap: keep the warning, stated plainly (next bullet).
- **Background:** for a Watch out, and for any Rule or Opinion against a tempting pattern, say where the trap comes from (which docs page, habit or repository leads there, or what went wrong when tried), when the evidence is known. Never invent provenance, and name no person. With no known or nameable source, keep the warning and say plainly why it tempts ("a common approach, because …"); a missing source never removes a warning. Only provenance-only Backgrounds (which say only which review found the point) may go.
- **Ask:** besides what §1.1 requires, cut a question whose answers change nothing. In decision graphs, the reason is an `Info: Why ask:` bullet.
- Write the reason about the design, never about who said it.

## Bad and tempting designs

- Record a design that fails, with why and what to do instead, in the subsection where an agent would try it; use §22 only if no topic fits. Builders report such designs through the body's §24.2 and §24.3.
  - Why: agents re-propose plausible designs already known not to work.
- Each catalogue entry names the smell, why it is bad, where it appears in real code, and the good pattern. Before-and-after pairs teach faster and double as test fixtures.
- The catalogue doubles as the Aztec review checklist (§23), so each entry carries evidence: where the value enters and where it is used, the missing control, and instances grouped by root cause. Keep a list of things not to flag beside it (§23.2).
  - Why: some correct v6 code looks like a defect to reviewers, and a list of those cuts false findings (§23.2).
- It is a **Rule** ("Don't …") only if it firmly breaks something. If it works but is extra work or usually beaten, it is an **Opinion** ("Avoid …") or a **Watch out**.
- Lead with the good pattern, stated positively.
  - Why: a rule stated only as a prohibition names the thing to avoid and can prompt it ("don't think of an elephant"); stating the good pattern first prompts what to do.
- When a real source tempts people to it (a template, old docs, an EVM habit, a popular repository), give the full point a `Background:` line saying so, and add a one-line "Tempting: …" entry to that subsection's Watch out, linking to it. When the temptation is real but its source is unknown or may not be named, still add the Tempting line and say plainly why it tempts ("a common approach, because …"); add the source when one is found. A missing source never removes a Tempting line, Watch out or Don't; only provenance-only text may go.
  - Why: an agent re-proposes a tempting design it was not warned about, whether or not anyone can say where the temptation comes from.
- A correct v6 pattern that keeps being reported as a defect goes in §23.2, with the condition under which it is still a finding.
- An agent hallucination seen more than once goes in §22.1 (the wrong belief, then the v6 truth, checked on source), or in the topic's Watch out.
- To find new tips, re-mine projects that keep a curated, pruned lessons file with an Aztec section (presto's `implementations-plan/lessons.md` is the model; ecosystem-tooling and nulo keep one too). Read projects not built with this skill sceptically: verify each tip against v6, and record anything wrong or EVM-shaped as a bad design instead.

## State of play

§1.1 defines the block and its five parts; §7.1 is the model. Writer notes:

- Put the block straight after Understand. Write each part as a top-level bullet (`- History:`, `- Tech debt today:`, `- What better looks like:`, `- Hard problems:`, `- Research and plans:`) with nested bullets.
- The subsection's own **Opinions** keep build-level opinions and point to What better looks like for the target design.
  - Why: the same judgement stated twice drifts.
- Full designs for Research and plans go in an issue, not the block.
  - Why: the reader must see the problem is understood without the skill carrying unreviewed designs.
- From an exhaustive research source, offer only the options it judges viable that survive your verification; a tempting non-viable one becomes a warning with why it fails.

## Worked examples

Each row is a bullet as first written, the label it went to, and why. The § is the subsection the bullet belongs to.

| Bullet | Goes to | Why |
|---|---|---|
| §5.26 "Don't store an `Option<T>` in a `PublicMutable`" | Rules | it does not compile |
| §7.9 "Don't set `to = self.address`" for a counterparty's proceeds | Rules, plus "Tempting:" in Watch out | the proceeds are locked; a first-party template does it |
| §10.6 "Never hard-code the per-transaction gas cap; read it from the node" | Rules | the cap differs between networks |
| §7.9 "Don't build a swap only from public functions and public balances" | Options (a public swap, with its leak and Fits when) | it works; it costs privacy, which some apps accept |
| §4.7 "Don't set a transaction's expiry exactly to an authorisation's deadline" | Rules, conditional ("If the deadline should not identify the authorisation, …") | it links the two only when that matters |
| §19.1 "Don't prove in early development" | Practices ("Turn proving off while iterating …") | the cost is time; nothing breaks |
| §5.27 "Don't store a hash of 8 or fewer fields in a note" | Opinions ("Avoid …") | it works; extra hashing and a preimage to deliver |
| §3.7 "Don't port ERC-20's separate approve-then-act transaction" | Opinions ("Avoid …", with when an earlier approval fits) | it works; two proofs and fees, standing authority |
| §10.6 "Don't use `fee: { estimateGas: true }`: v6 removed it" | Watch out | a fact about the API version |
| §20.1 "Don't call `env.impersonate(addr)` as older guides do" | Watch out (stale guide) | a fact about old docs |
| §5.11 "Opinion: the private-completion path of Aztec.nr's `UintNote` has design weaknesses and needs more design work" | Opinions | a judgement about a design |
| §10.6 "Leave the priority fee at the wallets' default of 0 unless you mean to tip" | Rules, conditional | a non-zero tip can identify the sender's wallet |
| §4.8 "Until wallets agree, prefer the counts common wallets already produce" | Deleted | no human backs it, it opposes the skill's Default, and it defers a privacy practice to current adoption |
| §4.8 "Wallets: pad every transaction" | Rules (a wallet requirement) | a maintainer's requirement; a v6.1.0 hook makes it possible; unpadded counts reveal which action ran |
| §7.9 "Tentative Default: separate logic contract" | "No default: depends on whether the logic is reused" | both shapes ship; the pick had no basis |
| §5.16 freeze-nullifier Default, proposed by an AI reviewer | Option, "not reviewed by anyone yet; may be weak" | no human or project backs it |
