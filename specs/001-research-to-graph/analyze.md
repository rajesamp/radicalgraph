# Consistency Analysis (`/analyze`)

**Branch**: `001-research-to-graph` | **Date**: 2026-06-28 (Rev 2) | **Constitution**: v1.1.0
**Inputs**: constitution.md, spec.md, clarify.md, plan.md, tasks.md, data-model.md, contracts/, security/threat-model.md, security/supply-chain-policy.md
**Purpose**: Cross-artifact consistency, coverage, and constitution-alignment check before implementation. Read-only — proposes fixes, changes nothing.

## Verdict (Rev 2)

**CLEARED FOR PHASE 1** once the two metric definitions below are set. Phase-0 artifact set
is complete (constitution → contracts, plus threat model + supply-chain policy). Blocking
clarifications **Q0–Q6 are now resolved** (defaults adopted, owner-overridable). No CRITICAL
or HIGH inconsistencies. All functional requirements map to tasks; data-model and contracts
enforce the constitution-critical invariants at storage and interface level. Two MEDIUM
items remain (SC-002/SC-003 metric definitions) — they gate *measurability*, not build start,
and have adopted defaults.

### What changed since Rev 1
- Q0–Q6 resolved → finding A3 closed.
- Added artifacts: data-model.md, contracts/ (api, pipeline-services, tool-broker),
  threat-model.md, supply-chain-policy.md.
- Constitution v1.0.0 → v1.1.0: Articles XII (Agents Rule of Two), XIII (Enforcement Below
  the Guard), XIV (MCP/Tool Metadata as Supply Chain); Art. X HMAC chaining.

## Findings

| ID | Severity | Area | Finding | Recommendation |
|----|----------|------|---------|----------------|
| A1 | MEDIUM | Measurability | SC-002 "meaningful / non-generic" lacks an operational definition until clarify Q8 is resolved. | Adopt the embedding-distinctness gate + human rubric (Q8 default); reference it from T027/T081. **Open.** |
| A2 | MEDIUM | Measurability | SC-003 depends on confidence-score semantics, undefined until clarify Q7. | Define blended 0–1 score (Q7 default) before Phase 1 build of T023/T032. **Open.** |
| A3 | ~~LOW~~ RESOLVED | Open decisions | Q1–Q6 now resolved (defaults adopted 2026-06-28). | ✅ Closed — clarify.md resolution log + spec Assumptions updated. |
| A4 | LOW | Terminology | "anchored intent" vs "anchoring intent". | Standardize on "anchored intent" (data-model + contracts now use it); "anchoring" = the PAIR verb. Largely closed. |
| A5 | LOW | Scope drift | Source "≥8 nodes" vs spec "≥8 possibilities." | Spec wording (possibilities) is stricter; kept. ✅ |
| A6 | INFO | Sequencing | Brief export Phase 1 (T036) vs export suite Phase 2 (T041–43). | Intentional. No change. |
| A7 | ~~INFO~~ RESOLVED | Persistence | Phase-1 save vs session-local. | Q6 resolved = session-local MVP; saved paths are in-session (no refresh-survival in MVP). ✅ |

No HIGH/CRITICAL findings. No duplicate or contradictory requirements detected.

## Security-article coverage (new in Rev 2)

| Article | Downstream coverage | OK? |
|---|---|---|
| XII Agents Rule of Two | tool-broker Rule 2; threat-model T1/T3; supply-chain §6 | ✅ |
| XIII Enforcement below guard | tool-broker Rules 4; threat-model T3/T5; supply-chain §2/§4/§6 | ✅ |
| XIV MCP supply chain | tool-broker registration + delta-quarantine; supply-chain §5; threat-model T2 | ✅ |
| X HMAC audit chaining | data-model AuditEvent; contracts audit obligations; supply-chain §7 | ✅ |

All four PAIR contracts (api, pipeline-services, tool-broker) trace every endpoint/method to
an FR + article. Data-model encodes the Art. II edge invariant as a storage rule. No
contradictions between contracts and spec detected.

## Requirement → Task coverage

| Requirement group | Requirements | Covering tasks | Covered? |
|---|---|---|---|
| Prompt & intent (US1) | FR-001..007 | T010–T015 | ✅ |
| Research & expansion (US2) | FR-010..017 | T020–T028 | ✅ |
| Graph & steering (US3) | FR-018..023 | T030–T037 | ✅ |
| Refine & export (US4) | FR-024..028 | T040–T046 | ✅ |
| Security & trust | FR-030..036 | T014, T020, T050–T056, T063–T064, T070–T076 | ✅ |

Every FR has ≥1 task. No orphan tasks (every task traces to an FR/Article/SC).

## Success criterion → verification coverage

| SC | Testable? | Verifying task | Note |
|----|-----------|----------------|------|
| SC-001 latency < 15s | Yes | T080 | Streaming (T035) supports it. |
| SC-002 ≥8 non-generic | Yes* | T081 | *Needs Q8 metric (A1). |
| SC-003 every edge reasoned+sourced | Yes* | T082 | *Needs Q7 confidence def (A2). |
| SC-004 path→brief < 3 min | Yes | T083 | Unaided usability test. |
| SC-005 zero unsourced-as-fact | Yes | T084 | Audited via Art. X logs. |
| SC-006 ≥70% find a direction | Yes | T085 | Session feedback. |

## Constitution alignment

| Article | Spec/Plan/Tasks evidence | Aligned? |
|---|---|---|
| I Intent before expansion | FR-007 gate · plan stage 2 · T013 | ✅ |
| II Research before claims | FR-014/016 · plan synthesis · T024/T025 | ✅ |
| III Graph as reasoning surface | FR-018..022 · T030–T034 | ✅ |
| IV Spec-driven output | FR-025 · T045 approval gate | ✅ |
| V Simplicity first | Non-goals · monolith-first plan | ✅ |
| VI Least privilege | FR-033 · T070 | ✅ |
| VII Untrusted input | FR-030..032 · T014/T020/T050 | ✅ |
| VIII Tool contract | FR-033 · T056 | ✅ |
| IX Supply chain | plan CI gates · T071–T075 | ✅ |
| X Audit | FR-035 · T054/T076 | ✅ |
| XI Privacy | FR-034/036 · T063/T064 | ✅ |

All eleven articles have explicit downstream coverage.

## Non-goal guardrails (negative checks)

| Non-goal | Enforced by | OK? |
|---|---|---|
| Not a generic mind-map | SC-002 distinctness gate (T027) | ✅ |
| No unsourced research as fact | FR-014/016, SC-005 (T084) | ✅ |
| No auto-code without reviewed spec | Art. IV, T045 | ✅ |
| Not optimized for virality | Success criteria target research quality, not engagement | ✅ |

## Tensions to resolve (design conflicts)

| Tension | Conflict | Resolution |
|---|---|---|
| "Research everything" vs. Simplicity First (Art. V) | Unbounded research breaks the MVP loop. | Bounded research-depth controls in the left panel (clarify Q11 scale caps). |
| "Graph of unknown possibilities" vs. Research Before Claims (Art. II) | Surprising paths often lack sources. | Label unsupported branches as hypotheses; never present as fact (FR-014/016). |
| "Spec Kit-ready output" vs. vague prompts | Vague input → incomplete export. | Clarify before export when blockers exist (FR-027). |
| "Advanced builder" persona vs. adoption breadth | Narrow persona may limit reach. | Optimize MVP for this persona first (clarify Q1 default A); expand later. |

## Go / No-Go gates

- ⛔ **Do not implement** until blocking clarify questions (Q1–Q6) are answered.
- ⛔ **Do not deploy** until the security constitution (Art. IX) is encoded as blocking CI gates.
- ✅ **Name cleared for use**: web UI name is **RadicalGraph** (Q0 resolved); formal trademark clearance still tracked in DR-01 before public launch.
- ⛔ **Do not allow external write actions** until tool contracts + human-approval gates exist (Art. VIII).

## Pre-implementation gate (Rev 2) — ALL CLOSED

1. ✅ Resolve clarify Q0–Q6 — done (2026-06-28).
2. ✅ SC-002 metric (Q8) + SC-003 confidence semantics (Q7) — **accepted 2026-06-28** (A1/A2 closed). All six success criteria now testable.
3. ✅ Phase-1 persistence (A7) — session-local.
4. ✅ Terminology (A4) — "anchored intent" standardized.
5. ✅ Security conformance — God Mode/SENTINEL pass complete (`security/god-mode-conformance.md`); P1–P5 satisfied.

## ✅ VERDICT: APPROVED → ready for `/implement` (Phase 1)

Feature `001-research-to-graph` is internally consistent, fully traced (every FR→task,
every SC testable, all 14 articles covered), security-conformant, and free of open blockers.
Begin the MVP slice per backlog.md (A1→A2→A4→B1→B2→B3→C1→C2→C3→C6), i.e. **task T010**.

**Standing external dependency (not a code blocker):** the `.dr` items remain for the product
owner's external research — DR-01 trademark clearance is required **before public launch**,
not before Phase 1 build.
