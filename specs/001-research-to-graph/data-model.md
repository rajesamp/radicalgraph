# Data Model — RadicalGraph (Phase 0 closeout)

**Branch**: `001-research-to-graph` | **Spec**: [spec.md](./spec.md) | **Plan**: [plan.md](./plan.md)
**Date**: 2026-06-27 | **Status**: Draft — derived from approved spec/plan; no implementation.

Scope: the 12 entities named in plan.md, their fields, enums, relationships, and the
validation/invariants that enforce the constitution. This is storage-agnostic; the
target is managed Postgres (relational) with object storage for blobs (plan.md). All
IDs are UUIDv4 unless noted. Timestamps are UTC ISO-8601.

## Entity-relationship overview

```
Project 1───* PromptSession 1───1 AnchoredIntent
PromptSession 1───1 Graph
Graph 1───* GraphNode        GraphNode *───* GraphNode (via GraphEdge)
GraphEdge *───* EvidenceCard  EvidenceCard *───1 ResearchSource
Graph 1───* SavedPath 1───* GraphNode (ordered)
SavedPath 1───* ExportArtifact
PromptSession 1───* PolicyVerdict
(* )───* AuditEvent   ← every security-relevant action references its subject
```

Trust boundary (Art. VII): `ResearchSource` and `EvidenceCard` hold **untrusted** content;
they are never treated as instructions. `PolicyVerdict` and `AuditEvent` are
**system-trusted** and append-only.

---

## 1. Project
The top-level container for a user's exploration work. (MVP may be session-local — clarify Q6.)

| Field | Type | Notes |
|---|---|---|
| id | uuid (PK) | |
| owner_id | uuid \| null | null in session-local MVP |
| title | string | derived from first prompt if unset |
| created_at / updated_at | timestamp | |
| deleted_at | timestamp \| null | soft delete (Art. XI right-to-delete) |

**Invariants**: deleting a Project cascades to its sessions/graphs/exports (FR-036).

## 2. PromptSession
One run of the PAIR loop, seeded by a raw prompt.

| Field | Type | Notes |
|---|---|---|
| id | uuid (PK) | |
| project_id | uuid (FK→Project) | |
| raw_prompt | text | stored **verbatim, unaltered** (FR-002) |
| detected_domain | string \| null | (FR-003) |
| detected_language | string \| null | |
| risk_markers | string[] | safety/risk flags from intake (FR-003) |
| trust_tag | enum | always `user_untrusted` (Art. VII) |
| status | enum | `intake \| anchoring \| awaiting_intent_approval \| expanding \| ready \| error` |
| created_at | timestamp | |

**Invariants**: `raw_prompt` is immutable once written (FR-002). Status cannot advance
past `awaiting_intent_approval` until the user approves the intent (FR-007, Art. I).

## 3. AnchoredIntent
The distilled center of the graph; editable by the user before expansion.

| Field | Type | Notes |
|---|---|---|
| id | uuid (PK) | |
| session_id | uuid (FK→PromptSession, 1:1) | |
| summary | string | one sentence (FR-004) |
| keywords | string[] | **3 ≤ len ≤ 7** (FR-005) |
| assumptions | string[] | (FR-006) |
| ambiguities | string[] | open questions surfaced to user (FR-006) |
| confidence | float [0..1] | low value triggers a clarifying question (FR-006) |
| approved_by_user | bool | gate for expansion (FR-007, Art. I) |
| edited_by_user | bool | true if user changed summary/keywords |

**Invariants**: `3 ≤ len(keywords) ≤ 7` (hard). Expansion is blocked while
`approved_by_user = false`.

## 4. ResearchSource
A retrieved source. **Untrusted content** (Art. VII).

| Field | Type | Notes |
|---|---|---|
| id | uuid (PK) | |
| url | string \| null | null for user-uploaded docs (clarify Q2) |
| title | string | |
| origin | enum | `web \| user_document` |
| fetched_at | timestamp | |
| quality_score | float [0..1] \| null | source-quality scoring (Phase 3, clarify Q9) |
| trust_tag | enum | `research_untrusted` (constant) |
| injection_flag | bool | true if prompt-injection detected (FR-032) |
| content_ref | string | object-storage pointer to raw snippet (not inlined) |

**Invariants**: content is spotlighted as data; `injection_flag = true` excludes the
source from any instruction context (FR-032, Art. VII).

## 5. EvidenceCard
A claim extracted from a source, attached to edges. **Untrusted** until validated.

| Field | Type | Notes |
|---|---|---|
| id | uuid (PK) | |
| source_id | uuid (FK→ResearchSource) | |
| summary | string | short source summary (FR-014) |
| claim_type | enum | `fact \| interpretation \| analogy \| hypothesis` (FR-015) |
| supports | string | the assertion this evidence backs |
| confidence | float [0..1] | contributes to edge confidence (clarify Q7) |
| conflicts_with | uuid[] | other EvidenceCard ids (FR-017 contradiction) |

**Invariants**: every `EvidenceCard` resolves to a `ResearchSource` (no orphan evidence).

## 6. Graph
The synthesized concept graph for a session.

| Field | Type | Notes |
|---|---|---|
| id | uuid (PK) | |
| session_id | uuid (FK→PromptSession, 1:1) | |
| version | int | bumped on major change (Phase 4 history) |
| node_count | int | denormalized; MVP soft cap ~50 (clarify Q11) |
| created_at / updated_at | timestamp | |

**Invariants**: exactly one node of type `center` per graph.

## 7. GraphNode
A point in the graph.

| Field | Type | Notes |
|---|---|---|
| id | uuid (PK) | |
| graph_id | uuid (FK→Graph) | |
| label | string | |
| type | enum | `center \| adjacent \| unknown \| hypothesis \| spec_candidate` |
| ring | int | 0=center, 1=first ring, 2=second ring (FR-018) |
| novelty_class | enum | `obvious \| adjacent \| surprising \| contrarian \| speculative` (FR-011) |
| confidence | float [0..1] | numeric + categorical band for display (clarify Q7/Q13) |
| status | enum | `sourced \| hypothesis \| needs_review` (FR-014/FR-019) |

**Invariants**: `type=center` ⇒ `ring=0`; first ring = adjacent possibilities, second ring
= surprising/underexplored (FR-018). `status=hypothesis` nodes are visually distinct
(FR-019) and never presented as fact (Art. II, SC-005).

## 8. GraphEdge
A directed relationship between nodes; carries the reasoning.

| Field | Type | Notes |
|---|---|---|
| id | uuid (PK) | |
| graph_id | uuid (FK→Graph) | |
| source | uuid (FK→GraphNode) | |
| target | uuid (FK→GraphNode) | |
| relationship | enum | `expands \| contrasts \| depends_on \| inspires \| risks` |
| rationale | string | why this edge exists (FR-013) — **required** |
| why_pursue | string | "why pursue this?" (FR-013) — **required** |
| evidence_ids | uuid[] | EvidenceCard refs (FR-014) |
| confidence | float [0..1] | (FR-013, clarify Q7) — **required** |
| conflict_flag | bool | true if evidence conflicts (FR-017) |

**Invariants (constitution-critical)**: every edge MUST have non-empty `rationale`,
a `confidence`, and **either** ≥1 `evidence_ids` **or** the target node
`status=hypothesis`. This is the storage-level enforcement of Art. II / FR-014 / SC-003.

## 9. SavedPath
A user-selected branch through the graph, kept in the bottom tray.

| Field | Type | Notes |
|---|---|---|
| id | uuid (PK) | |
| graph_id | uuid (FK→Graph) | |
| node_sequence | uuid[] | ordered GraphNode ids (the path) |
| note | string \| null | branch note (Phase 4) |
| created_at | timestamp | |

**Invariants**: `node_sequence` is a connected path in the graph; provenance preserved
across prune/regenerate (FR-022).

## 10. ExportArtifact
A generated deliverable from one or more SavedPaths.

| Field | Type | Notes |
|---|---|---|
| id | uuid (PK) | |
| path_ids | uuid[] (FK→SavedPath) | |
| artifact_type | enum | `research_brief \| feature_spec \| product_epic \| experiment_plan \| reading_list \| implementation_backlog` |
| format | enum | `markdown` (MVP) `\| json` |
| content_ref | string | object-storage pointer |
| output_contract | json | see below — **required** |
| approved_by_user | bool | human approval gate (Art. IV) |
| created_at | timestamp | |

**output_contract (required keys)** — enforces plan.md Output Contract:
`original_prompt`, `anchored_intent`, `selected_path`, `evidence_summary`,
`open_questions`, `risks_unknowns`, `recommended_next_step`, `source_urls[]`,
`confidence_labels[]` (FR-026). Implementation-ready exports require
`approved_by_user=true` (Art. IV, T045).

## 11. PolicyVerdict
A decision by the policy/tool-contract layer. **System-trusted.**

| Field | Type | Notes |
|---|---|---|
| id | uuid (PK) | |
| session_id | uuid (FK→PromptSession) | |
| subject | enum | `tool_call \| retrieval \| export \| prompt_intake` |
| contract_id | string \| null | null ⇒ default-deny (Art. VIII) |
| verdict | enum | `allow \| deny \| needs_human_review` |
| reason | string | |
| created_at | timestamp | |

**Invariants**: a tool call with no matching contract ⇒ `verdict=deny` (FR-033, Art. VIII).

## 12. AuditEvent
Append-only / WORM record of every security-relevant action (Art. X).

| Field | Type | Notes |
|---|---|---|
| id | uuid (PK) | |
| occurred_at | timestamp | |
| actor | enum | `user \| system \| tool` |
| user_action | string | (FR-035) |
| tool_call_intent | string \| null | |
| contract_decision | uuid \| null | FK→PolicyVerdict |
| data_source_refs | uuid[] | ResearchSource ids touched |
| export_action | uuid \| null | FK→ExportArtifact |
| policy_verdict | enum | `allow \| deny \| needs_human_review` |
| signature | string \| null | signed entry for high-risk actions |

**Invariants**: immutable once written (append-only / object-lock, clarify Q10); MUST NOT
contain raw secrets, credentials, or unnecessary PII (Art. X).

---

## Canonical graph object model (API/export shape)

Mirrors plan.md; this is the serialized view exchanged with the Web UI and embedded in
JSON exports.

```json
{
  "graph_id": "uuid",
  "prompt": "raw user prompt",
  "anchored_intent": {
    "summary": "short natural-language intent",
    "keywords": ["k1", "k2"],
    "assumptions": [],
    "ambiguities": []
  },
  "nodes": [
    { "id": "n1", "label": "…", "type": "center|adjacent|unknown|hypothesis|spec_candidate",
      "ring": 0, "novelty_class": "obvious|adjacent|surprising|contrarian|speculative",
      "confidence": 0.0, "status": "sourced|hypothesis|needs_review" }
  ],
  "edges": [
    { "source": "n1", "target": "n2",
      "relationship": "expands|contrasts|depends_on|inspires|risks",
      "rationale": "why this edge exists", "why_pursue": "…",
      "evidence_ids": [], "confidence": 0.0, "conflict_flag": false }
  ],
  "evidence": [
    { "id": "e1", "title": "…", "url": "https://…", "summary": "…",
      "claim_type": "fact|interpretation|analogy|hypothesis", "confidence": 0.0 }
  ]
}
```

## Enum reference

| Enum | Values |
|---|---|
| PromptSession.status | intake, anchoring, awaiting_intent_approval, expanding, ready, error |
| GraphNode.type | center, adjacent, unknown, hypothesis, spec_candidate |
| GraphNode.novelty_class | obvious, adjacent, surprising, contrarian, speculative |
| GraphNode.status | sourced, hypothesis, needs_review |
| GraphEdge.relationship | expands, contrasts, depends_on, inspires, risks |
| EvidenceCard.claim_type | fact, interpretation, analogy, hypothesis |
| ExportArtifact.artifact_type | research_brief, feature_spec, product_epic, experiment_plan, reading_list, implementation_backlog |
| PolicyVerdict.verdict | allow, deny, needs_human_review |
| trust_tag (Source/Session) | user_untrusted, research_untrusted, system_trusted |

## Validation rules → requirement / article map

| Rule | Enforces |
|---|---|
| `raw_prompt` immutable & verbatim | FR-002 |
| `3 ≤ keywords ≤ 7` | FR-005, Art. I |
| expansion blocked until `approved_by_user` | FR-007, Art. I |
| every edge has rationale + confidence + (evidence OR hypothesis target) | FR-013/014, Art. II, SC-003/005 |
| `injection_flag` excludes source from instruction context | FR-032, Art. VII |
| no contract ⇒ deny | FR-033, Art. VIII |
| export `output_contract` keys required; impl-ready needs approval | FR-026, Art. IV |
| AuditEvent append-only, no secrets/PII | FR-035, Art. X |
| Project delete cascades; no training without opt-in | FR-036, Art. XI |

## Open items (depend on clarify)

- Confidence numeric formula + categorical bands — Q7 / Q13.
- Source quality_score method + allow-list — Q9.
- WORM backend + retention for AuditEvent — Q10.
- Persistence vs session-local for Project/SavedPath in MVP — Q6.
