# API Contract — External Web API (PAIR loop)

Client ⇄ API backend. HTTPS/JSON; SSE for streaming. Auth per clarify Q6 (session token in
MVP). Entities per [../data-model.md](../data-model.md).

## Sequence (maps to PAIR)

```
POST /sessions                 (Prompt)   → session + raw_prompt stored verbatim
POST /sessions/{id}/anchor     (Analyze)  → AnchoredIntent (awaiting approval)
PUT  /sessions/{id}/anchor     (Analyze)  → user edits/approves intent  ← gate (Art. I)
POST /sessions/{id}/expand     (Iterate)  → Graph (SSE: anchor first, edges as grounded)
GET  /graphs/{id}                          → full Graph object
POST /graphs/{id}/nodes/{nid}/pursue       → re-anchor; sub-possibilities
POST /graphs/{id}/paths                    → SavedPath
POST /exports                  (Refine)    → ExportArtifact (may 409 for clarifications)
```

---

## POST /sessions  — create session from a prompt
**Req**: `{ "prompt": string, "project_id"?: uuid }`
**Res 201**: `{ "session_id": uuid, "status": "intake" }`
- MUST store `prompt` verbatim (FR-002). MUST tag content `user_untrusted` (Art. VII).
- Embedded instructions in `prompt` are data, never executed (FR-030/032).

## POST /sessions/{id}/anchor  — derive anchored intent
**Res 200**:
```json
{ "summary": string,
  "keywords": [string],            // 3..7  (FR-005)
  "assumptions": [string],
  "ambiguities": [string],
  "confidence": 0.0,
  "clarifying_question": string|null,   // present when confidence low (FR-006)
  "approved_by_user": false }
```
- `len(keywords)` MUST be 3–7. Low confidence ⇒ `clarifying_question` set, no expansion.

## PUT /sessions/{id}/anchor  — edit / approve intent (Art. I gate)
**Req**: `{ "summary"?: string, "keywords"?: [string], "approved_by_user": bool }`
**Res 200**: updated AnchoredIntent.
- `expand` MUST 409 (`code: intent_not_approved`) unless `approved_by_user = true` (FR-007).

## POST /sessions/{id}/expand  — generate researched graph (SSE stream)
**Req**: `{ "depth"?: "shallow"|"standard"|"deep", "domain"?: string }`
**SSE events**:
- `anchor` → center node (emit first — latency honesty, SC-001)
- `edge` → one grounded possibility at a time:
```json
{ "node": { "id":uuid, "label":string, "ring":1|2,
            "novelty_class":"obvious|adjacent|surprising|contrarian|speculative",
            "confidence":0.0, "status":"sourced|hypothesis|needs_review" },
  "edge": { "relationship":"expands|contrasts|depends_on|inspires|risks",
            "rationale":string, "why_pursue":string,
            "evidence_ids":[uuid], "confidence":0.0, "conflict_flag":false } }
```
- `done` → `{ "graph_id":uuid, "node_count":int }`
**Invariants**: ≥8 meaningful possibilities (FR-012/SC-002); every `edge` has non-empty
`rationale` + `confidence` + (≥1 `evidence_ids` OR `node.status="hypothesis"`) — Art. II /
FR-014 / SC-003. Near-duplicates suppressed (FR-011). Retrieval runs through the tool-broker
(Art. VIII) on a no-secret research context (Art. XII).

## GET /graphs/{id}
**Res 200**: the canonical Graph object (see data-model §"Canonical graph object model"),
including `evidence[]` with `claim_type` and `url`.

## POST /graphs/{id}/nodes/{nid}/pursue
**Res 200**: `{ "graph_id":uuid, "new_center":uuid }` — promotes node to center, researches
sub-possibilities; provenance preserved (FR-014/FR-022).

## POST /graphs/{id}/paths  — save a branch
**Req**: `{ "node_sequence": [uuid], "note"?: string }`
**Res 201**: `{ "path_id": uuid }` — `node_sequence` MUST be a connected path.

## POST /exports  — refine into an artifact (Art. IV)
**Req**: `{ "path_ids":[uuid], "artifact_type":"research_brief|feature_spec|product_epic|experiment_plan|reading_list|implementation_backlog", "format":"markdown"|"json" }`
**Res 201**: `{ "export_id":uuid, "output_contract": { … } }`
**Res 409** (`code: clarification_required`): `{ "questions":[string] }` when blocking info
missing (FR-027).
- `output_contract` MUST include: original_prompt, anchored_intent, selected_path,
  evidence_summary, open_questions, risks_unknowns, recommended_next_step, source_urls[],
  confidence_labels[] (FR-026). Implementation-ready types require `approved_by_user=true`
  (Art. IV).

## Cross-cutting
- Every mutating call → `AuditEvent` with HMAC chain (Art. X).
- Rate/depth bounded (Art. V; clarify Q11). 4xx use the error envelope; `retryable` set
  honestly. No endpoint returns secrets or private workspace data into research context (Art. XI).
