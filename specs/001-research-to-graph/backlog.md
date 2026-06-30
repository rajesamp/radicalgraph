# Implementation-Ready Backlog

**Branch**: `001-research-to-graph` | **Date**: 2026-06-27
**Source**: spec.md (FRs/SCs), plan.md (architecture), tasks.md (work items)
**Status**: Ready to pull once spec + plan are approved and clarify Q1–Q6 are resolved.

Estimates: S ≤ 1d, M ≤ 3d, L ≤ 1wk, XL > 1wk. WSJF-style priority is qualitative
(P1 = MVP-critical). Each item lists acceptance criteria and the requirements it closes.

## Epic A — Prompt → Anchored Intent (P1, MVP)

**A1. Prompt intake & verbatim storage** — `M` — FR-001, FR-002
- AC: raw prompt stored unaltered; domain/objective detected; injection text stored as data, never acted on.

**A2. Intent anchoring engine** — `L` — FR-003, FR-004, FR-005
- AC: returns one-sentence summary + 3–7 keywords; lists assumptions & ambiguities.

**A3. Low-confidence clarifying question** — `M` — FR-006
- AC: below confidence threshold → one targeted clarifying question instead of a guess.

**A4. Intent approval gate** — `S` — FR-007, Art. I
- AC: user edits/confirms intent + keywords before any expansion; no auto-expand.

## Epic B — Researched Possibility Expansion (P1, MVP)

**B1. Research retrieval (untrusted)** — `L` — FR-003, FR-030, Art. VII–VIII
- AC: search within rate/domain limits; content tagged untrusted; source metadata captured.

**B2. Possibility generation + classification** — `L` — FR-010, FR-011, FR-012
- AC: ≥8 candidates from researched material; each classed obvious/adjacent/surprising/contrarian/speculative.

**B3. Rationale, confidence, evidence, hypothesis labels** — `M` — FR-013, FR-014, FR-015, FR-016
- AC: every possibility has rationale + confidence + "why pursue this?"; sourced → evidence summary w/ claim_type; unsourced → hypothesis label & distinct styling.

**B4. Conflict & distinctness gates** — `M` — FR-017, FR-012, SC-002
- AC: conflicting evidence flagged; embedding-distinctness gate rejects near-duplicates so ≥8 are non-generic.

## Epic C — Interactive Concept Graph (P1, MVP)

**C1. Three-panel + bottom-tray shell** — `M` — FR-023, UX
- AC: left controls · center canvas · right evidence · bottom tray render and resize.

**C2. Graph render: center + 2 rings, sourced vs hypothesis** — `L` — FR-018, FR-019
- AC: center = anchored intent; first/second ring visually distinct; sourced vs hypothesis distinct.

**C3. Edge inspection panel** — `M` — FR-020
- AC: selecting an edge shows rationale, confidence, evidence, risks/counterarguments, next actions.

**C4. Steering: expand / prune / save / compare / regenerate** — `L` — FR-021, FR-022
- AC: each action works; provenance preserved on remaining nodes; saved branches land in tray.

**C5. Streaming render** — `M` — SC-001
- AC: anchor shows first; edges stream in as grounded; no frozen UI.

**C6. Markdown research-brief export (MVP)** — `S` — FR-025 (partial)
- AC: one-click Markdown brief with prompt, intent, path, evidence, next step.

## Epic D — Refine into Spec Kit Artifacts (P2)

**D1. Feature-spec export** — `M` — FR-025, FR-026
- AC: problem, goals, non-goals, user stories, requirements, metrics, open questions, sources+confidence.

**D2. Multi-artifact export (epic / experiment plan / reading list)** — `M` — FR-028
- AC: same path re-exports to ≥3 artifact types without losing provenance.

**D3. Pre-export clarifying questions** — `S` — FR-027
- AC: blocking gaps trigger questions before generation.

**D4. Human approval checkpoint** — `S` — Art. IV
- AC: implementation-ready output requires explicit user approval.

## Epic E — Research Quality & Safety Hardening (P2/P3)

**E1. Prompt-injection detection on retrieved content** — `L` — FR-032, Art. VII
**E2. Source-quality scoring + allow-list** — `M` — Art. VIII (clarify Q9)
**E3. Claim classification + contradiction detection** — `M` — FR-015, FR-017
**E4. Default-deny tool-call broker w/ contracts** — `L` — FR-033, Art. VIII
**E5. Append-only audit logging** — `M` — FR-035, Art. X

## Epic F — Persistence & Projects (P3)

**F1. Project workspace + saved graphs + reopen** — `L` — FR-022
**F2. Version history + branch notes + export history** — `M`
**F3. Delete + no-train-without-opt-in + data separation** — `M` — FR-034, FR-036, Art. XI

## Epic G — Production Readiness / Supply Chain (Release gate)

**G1. Least-privilege deploy (dedicated SAs, no default compute SA)** — `M` — Art. VI
**G2. Hardened base images pinned by digest** — `S` — Art. IX
**G3. SBOM generation (Syft/CycloneDX) stored per build** — `S` — Art. IX
**G4. cosign signing** — `S` — Art. IX
**G5. SLSA provenance + admission verification** — `M` — Art. IX
**G6. CI deploy gates (block unsigned / no SBOM / critical vuln / unapproved base / no provenance)** — `M` — Art. IX
**G7. WORM audit storage + retention** — `M` — Art. X (clarify Q10)

## Suggested first sprint (MVP slice)

A1 → A2 → A4 → B1 → B2 → B3 → C1 → C2 → C3 → C6, then validate against SC-001/002/003/005.
This delivers the narrowest end-to-end PAIR loop: prompt → approved intent → ≥8
sourced/hypothesis-labeled possibilities in an interactive graph → Markdown brief.

## Definition of Done (per item)

Code + tests pass · acceptance criteria met · provenance preserved where applicable ·
no Article VII/VIII regression · audit events emitted for security-relevant actions ·
demoed against the cited requirement.
