# Clarifying Questions — Prompt-to-Research Idea Exploration

**Phase**: `/clarify` | **Spec**: [spec.md](./spec.md) | **Status**: Open — resolve before plan approval

Each question is rated by **impact** (how much the answer reshapes scope/architecture).
A recommended default is given so the spec can proceed under stated assumptions if an
answer is deferred. Questions Q1–Q6 are carried from the source plan's open questions;
Q7–Q11 surface ambiguities found while formalizing the spec.

## Resolved

### Q0 — Product / web UI name *(impact: high)* — ✅ RESOLVED: **RadicalGraph**
Decided by product owner (2026-06-27). GenAIdea retired; RadicalGraph confirmed as the
web UI name (pending formal trademark clearance tracked in `research/radicalgraph.dr` DR-01).

## Blocking (must answer before `/plan` is approved)

### Q1 — Initial target domain *(impact: high)*
Which domain should the MVP optimize research quality for first?
- A. AI security  · B. Cloud architecture · C. Product discovery · D. Academic research · E. General technical exploration
- **Recommended default**: **A — AI security** (matches the primary persona and the example prompt; narrowing improves retrieval quality and lets us tune source allow-lists).

### Q2 — Research sources at MVP *(impact: high)*
Should MVP research use only open web search, or also user-provided documents?
- A. Web search only · B. Web + user-uploaded docs from day one
- **Recommended default**: **A — web search only** for MVP; user documents in Phase 3+ (keeps the untrusted-input surface and RAG complexity smaller early; Article VII still applies to web content).

### Q3 — Intent approval gate *(impact: high)*
Is graph expansion fully automatic, or does the user approve the anchored intent first?
- A. User approves intent before expansion · B. Auto-expand, allow edit after
- **Recommended default**: **A — user approves first.** Directly required by Article I (Intent Before Expansion) and FR-007.

### Q4 — First export target *(impact: medium)*
Which export artifact ships first?
- A. Research brief · B. Feature spec · C. Product epic · D. Implementation task list
- **Recommended default**: **A — research brief** (Phase 1), then **B — feature spec** (Phase 2), matching the phased plan.

### Q5 — Deployment platform assumption *(impact: medium)*
Which platform should the first implementation assume?
- A. Managed container platform (e.g., Cloud Run / ECS) · B. Kubernetes · C. PaaS (e.g., Fly/Render)
- **Recommended default**: **A — managed container platform** with least-privilege service identity (simplest path to satisfy Articles VI and IX without K8s admission-controller overhead early).

### Q6 — Auth/persistence in MVP *(impact: medium)*
Do saved projects require authentication in MVP, or is the first version local/session-based?
- A. Session/local only · B. Lightweight auth + persisted projects
- **Recommended default**: **A — session/local only** for MVP; persistence + auth in Phase 4. (Confirm: does Phase 1 "save to bottom tray" need to survive a refresh? If yes, minimal persistence is pulled earlier.)

## Non-blocking (resolve before the relevant phase)

### Q7 — Confidence score semantics *(impact: medium)*
What does the per-edge confidence score represent, and on what scale?
- Options: source-strength only · model self-assessed plausibility · a blended score
- **Recommended default**: a **blended 0–1 score** combining source quality and corroboration, with the breakdown shown on hover. Needs definition before SC-003 is testable.

### Q8 — "Meaningful / non-generic" measurement *(impact: medium)*
How is SC-002's "≥8 meaningful, non-generic possibilities" evaluated?
- Options: human rubric rating · embedding-distinctness threshold · both
- **Recommended default**: **both** — an embedding-distinctness gate at generation plus a periodic human rubric for SC-002 reporting.

### Q9 — Source quality / allow-list policy *(impact: medium, security)*
Are research domains allow-listed, scored, or open? (Ties to Articles VII–VIII rate/domain limits.)
- **Recommended default**: **scored, with a configurable allow-list per domain selector**; default-deny for non-HTTP(S) and known low-trust sources.

### Q10 — Audit log retention & WORM backend *(impact: medium, security)*
What retention period and which WORM-capable store (e.g., object-lock bucket) backs audit logs?
- **Recommended default**: **object storage with object-lock / retention policy, 1-year retention**; finalize in Phase 5.

### Q11 — Graph scale limits *(impact: low)*
What are the max nodes/rings before the UI paginates or summarizes?
- **Recommended default**: soft cap ~50 nodes / 2 rings in MVP; expand via "deepen" actions rather than rendering everything at once.

### Q12 — Citation placement *(impact: low)*  (from starting-point doc)
Should citations appear directly on graph edges, or only in the right-hand evidence panel?
- **Recommended default**: a compact source badge on the edge (count + top source), full
  citations in the evidence panel — keeps the canvas legible (Art. III) while satisfying
  "every edge has a source summary" (SC-003).

### Q13 — Confidence display format *(impact: low)*  (from starting-point doc; pairs with Q7)
Should confidence be shown numeric, categorical, or both?
- **Recommended default**: **both** — a 0–1 numeric score (semantics per Q7) surfaced as a
  categorical band (Low / Medium / High) on the node, numeric on hover.

## Resolution log

Blocking questions resolved by adopting the recommended defaults (provisional — product
owner may override any row before Phase 1 kickoff without reopening the spec).

| ID | Decision | Decided by | Date |
|----|----------|-----------|------|
| Q0 | Name = **RadicalGraph** | Product owner | 2026-06-27 |
| Q1 | Target domain = **AI security** (MVP) | Default adopted | 2026-06-28 |
| Q2 | Sources = **web search only** (MVP); user docs Phase 3+ | Default adopted | 2026-06-28 |
| Q3 | **User approves anchored intent before expansion** | Default adopted (Art. I) | 2026-06-28 |
| Q4 | First export = **research brief** (P1) → feature spec (P2) | Default adopted | 2026-06-28 |
| Q5 | Platform = **managed container platform** w/ least-priv identity | Default adopted | 2026-06-28 |
| Q6 | MVP = **session-local** (no auth); persistence + auth Phase 4 | Default adopted | 2026-06-28 |

**Metric definitions accepted 2026-06-28** (closes analyze.md A1/A2, makes all 6 SCs testable):
- **Q7 confidence formula** = blended **0–1** score = `0.5·source_quality + 0.3·corroboration + 0.2·model_plausibility`; calibrated against held-out labels; breakdown shown on hover.
- **Q8 non-generic metric** = candidate accepted only if min pairwise cosine distance to existing edges ≥ **0.25** (embedding-distinctness gate) **and** passes a periodic human rubric for SC-002 reporting.

**Remaining non-blocking (adopted defaults, finalize in-phase):** Q9 source allow-list,
Q10 WORM retention (1 yr), Q11 graph caps (~50 nodes/2 rings), Q12 citation placement
(edge badge + panel), Q13 confidence display (numeric + Low/Med/High band).
