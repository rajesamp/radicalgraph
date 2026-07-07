# Tasks: Prompt-to-Research Idea Exploration (PAIR Loop)

**Branch**: `001-research-to-graph` | **Spec**: [spec.md](./spec.md) | **Plan**: [plan.md](./plan.md)

`[P]` = parallelizable. Each task cites the requirement(s)/article(s) it satisfies.
**Gate**: Phase 1+ implementation begins only after spec + plan are approved (Article IV).

## Phase 0 — Setup & Constitution (this artifact set)  ✅ DONE

- [x] T001 Commit constitution, spec, clarify, plan, tasks, analyze, backlog under `docs/spec-kit/` (or `.specify/` + `specs/`).
- [x] T002 Resolve blocking clarify questions Q1–Q6; record in clarify.md resolution log.
- [x] T003 [P] Draft initial threat model (untrusted inputs, injection, tool misuse). → Art. VII, VIII
- [x] T004 [P] Draft supply-chain policy (approved base images, signing, SBOM, gates). → Art. IX
- [x] T005 Define data-model.md and graph object-model contract. → Key Entities

## Phase 1 — MVP research → graph loop (US1–US3, P1) → MVP  ✅ IMPLEMENTED (app/)

### Analyze: Prompt → intent (US1)
- [x] T010 Prompt intake: store raw text verbatim; detect domain/objective. → FR-001, FR-002
- [x] T011 Intent anchoring: one-sentence summary + 3–7 keywords. → FR-004, FR-005
- [x] T012 Surface assumptions/ambiguities; clarifying question on low confidence. → FR-006
- [x] T013 Intent approval gate (user confirms/edits before expansion). → FR-007, Art. I
- [x] T014 Treat prompt as data; no execution of embedded instructions. → FR-030, FR-032, Art. VII
- [x] T015 [P] Tests for US1 acceptance + empty/one-word/multi-intent/injection edge cases.

### Iterate: research expansion (US2)
- [x] T020 Research retrieval within rate/domain limits; isolate content as untrusted. → FR-003, FR-030, Art. VII–VIII
- [x] T021 Possibility generation from researched material (not keyword match). → FR-010
- [x] T022 Classify candidates obvious/adjacent/surprising/contrarian/speculative. → FR-011
- [x] T023 Attach rationale + confidence + "why pursue this?" per possibility. → FR-013
- [x] T024 Attach evidence summary + claim_type, or hypothesis label. → FR-014, FR-015, Art. II
- [x] T025 Downgrade/flag unsupported & high-risk claims. → FR-016, SC-005
- [x] T026 Conflict detection across sources. → FR-017
- [x] T027 Distinctness gate ensuring ≥8 meaningful, non-generic possibilities. → FR-012, SC-002
- [x] T028 [P] Tests for US2 acceptance + no-distinct-possibilities + source-timeout cases.

### Graph UX (US3)
- [x] T030 Three-panel layout: left controls · center canvas · right evidence · bottom tray. → FR-023, UX
- [x] T031 Render center + first ring + second ring; distinguish sourced vs hypothesis. → FR-018, FR-019
- [x] T032 Edge selection → rationale, confidence, evidence, risks, next actions. → FR-020
- [x] T033 Expand / prune / save / compare / regenerate branches. → FR-021
- [x] T034 Preserve provenance through all graph mutations. → FR-022
- [x] T035 [P] Streaming render (anchor first, edges as grounded) for SC-001 latency honesty.
- [x] T036 Markdown research-brief export (manual). → FR-025 (partial)
- [x] T037 [P] Tests for US3 acceptance scenarios.

**Checkpoint (MVP):** prompt → approved intent → ≥8 sourced/hypothesis-labeled edges in an interactive graph → Markdown brief. Independently demoable.

## Phase 2 — Spec export & review gates (US4, P2)  ✅ IMPLEMENTED (app/)

- [x] T040 Save graph branches to bottom tray; compare mode. → FR-021, FR-023
- [x] T041 Feature-spec export (problem, goals, non-goals, stories, requirements, metrics, open questions). → FR-025
- [x] T042 Product-epic + experiment-plan + reading-list (+ impl-backlog) exports from same path. → FR-028
- [x] T043 Output contract on every export (prompt, intent, path, evidence, risks, next step, sources+confidence). → FR-026
- [x] T044 Clarifying-question generation for blocking ambiguity before export. → FR-027
- [x] T045 Human approval checkpoint before implementation-ready output. → Art. IV
- [x] T046 [P] Tests for US4 acceptance scenarios. (test_exports.py — 7 tests)

## Phase 3 — Research quality & safety hardening  ✅ IMPLEMENTED (app/)

- [x] T050 Prompt-injection detection on retrieved content (safety.py: unicode-tag/zero-width/bidi/HTML-comment/marker). → FR-032, Art. VII
- [x] T051 Source-quality scoring + allow-list policy (analysis.score_source). → Art. VIII, clarify Q9
- [x] T052 Claim classification (analysis.classify_claim). → FR-015
- [x] T053 Contradiction detection surfacing (analysis.detect_conflicts → edge.conflict_flag). → FR-017
- [x] T054 Audit logging of research + excluded content (orchestrator + audit.py). → FR-035, Art. X
- [x] T055 Human-review states for risky/conflicting outputs (synthesizer → NEEDS_REVIEW). → FR-016
- [x] T056 Default-deny tool-call broker with explicit contracts (broker.py, Phase 1). → FR-033, Art. VIII
- [x] **Live research provider interface** (providers.LiveResearchProvider) — same `retrieve()` interface, runs the hardening pipeline; offline-testable via injected `search_fn`.

## Phase 4 — Persistence, projects, collaboration  ✅ IMPLEMENTED (app/)

- [x] **Deeper exploration (FR-014/015)** — pursue (new center + lineage), prune, re-anchor, undo with a graph-snapshot history stack (orchestrator).
- [x] T060 Project workspace + saved graphs + reopen (Project entity; persistence.py JSON snapshot/restore). → FR-022
- [x] T061 Version history of major graph changes (graph.version + undo history). 
- [x] T062 Branch notes (SavedPath.note) + export history (orchestrator.export_history).
- [x] T063 Delete projects/exports; no-train default (Project.train_opt_in=False). → FR-036, Art. XI
- [x] T064 Workspace/research data separation (workspace_notes never sent to research). → FR-034, Art. XI
- [x] T065 [P] Optional team review comments (Comment entity + endpoints).

## Phase 5 — Production readiness (Article IX gating)  ✅ IMPLEMENTED (deploy/ + .github/workflows/)

- [x] T070 Least-privilege deploy: dedicated service accounts; no default compute SA. → Art. VI
- [x] T071 Hardened base images (distroless/Wolfi), pinned by digest. → Art. IX
- [x] T072 SBOM generation (Syft/CycloneDX) stored per build. → Art. IX
- [x] T073 cosign image/artifact signing. → Art. IX
- [x] T074 SLSA provenance attestation + admission verification. → Art. IX
- [x] T075 CI deploy gates: block unsigned / missing SBOM / critical vuln / unapproved base / missing provenance. → Art. IX
- [x] T076 WORM-capable audit storage with retention (clarify Q10). → Art. X

## Phase 6 — Validate (against success criteria)  🟡 AUTOMATED SCs PASS · user-study SCs pending

> Maps to the Spec Kit `/validate` phase — the 8th workflow step after `/implement`.

- [x] T080 SC-001 latency (intent < 15s). · T081 SC-002 ≥8 non-generic (rubric+embedding). · T082 SC-003 100% edges with reason+confidence+evidence/label. — automated in `tests/test_validation.py`
- [ ] T083 SC-004 path→feature brief < 3 min unaided. · [x] T084 SC-005 zero unsourced claims as fact (audit — `test_validation.py`). · [ ] T085 SC-006 ≥70% users find a direction to pursue.
  - T083 / T085 require moderated user studies — cannot be automated; run before GA.

## Dependencies

- Phase 1 depends on Phase 0 (T001–T005).
- US2 depends on US1 anchor output; US3 depends on US2 graph output.
- Phase 2 depends on Phase 1; Phase 3 hardens Phases 1–2; Phase 4 depends on Phase 1.
- Phase 5 is release-gating across all; Phase 6 validates before GA.
