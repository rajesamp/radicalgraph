# RadicalGraph — Phases 1–4 (implementation)

Runnable implementation of the **PAIR loop** (Prompt → Analyze → Iterate → Refine) with the
**SENTINEL** security spine, built to `specs/001-research-to-graph` (constitution v1.1.0).
Covers **Phase 1** (MVP research→graph loop, US1–US3), **Phase 2** (spec export & review
gates, US4), **Phase 3** (research quality & safety hardening), and **Phase 4** (deeper
exploration + persistence + projects + privacy). **No external keys or network required**:
it ships offline providers; a live provider drops into the same interface.

## Run

```bash
cd app/backend
python3 run_tests.py          # 19 tests, stdlib only — no install needed
# optional web app (needs pip):
pip install -r requirements.txt
uvicorn radicalgraph.api:app --port 8000      # then open http://localhost:8000
```

The browser UI (`app/frontend/index.html`) is served at `/`: left = prompt + intent
approval, center = the concept graph, right = evidence/rationale, bottom tray = saved paths
+ export. The pure-Python core runs without the web layer (see `run_tests.py`).

## What works (MVP)

1. **Prompt** → session, prompt stored verbatim, treated as untrusted.
2. **Analyze** → anchored intent: one-line summary + 3–7 keywords + assumptions/ambiguities;
   thin prompts get a clarifying question instead of a fabricated answer.
3. **Approval gate** → expansion is blocked until the user approves the intent (Art. I).
4. **Iterate** → ≥8 distinct researched possibilities, first/second ring, each with rationale,
   "why pursue", confidence (blended formula), and either evidence (from the seeded corpus) or
   an explicit **hypothesis** label — never unsourced-as-fact.
5. **Refine** → save a path, export a Markdown **research brief** with the full output contract
   (prompt, intent, path, evidence, open questions, risks, next step, source URLs, confidence).
6. **Security spine** — SENTINEL tool-broker (M0–M4 verdicts, default-deny, Rule of Two,
   metadata-egress block, injection-override block, output DLP, MCP delta quarantine) +
   HMAC-chained audit log.

### Phase 2 — spec export & review gates (US4)

7. **Multi-artifact export** — research brief, **feature spec**, product epic, experiment
   plan, reading list, implementation backlog — all from the same selected path, each with
   the full output contract (FR-026/028).
8. **Pre-export clarifying questions** (FR-027) — exporting an all-hypothesis path (or an
   unresolved intent) returns blocking questions first; the API replies `409
   clarification_required`. Acknowledge to proceed.
9. **Human approval checkpoint** (Art. IV) — implementation-ready artifacts (feature spec,
   product epic, impl. backlog) require explicit approval; the API replies `409
   approval_required` until `approved=true`.
10. **Compare mode** — side-by-side summary of saved paths (labels, avg confidence, sourced
    vs hypothesis counts).

### Phase 3 — research quality & safety hardening

11. **Injection/concealment scanner** (`safety.py`) — flags hidden Unicode-tag chars,
    zero-width chars, bidi overrides, HTML-comment-concealed text, and instruction markers;
    flagged research content is **excluded from instruction context** and audited (FR-032).
12. **Source allow-list + quality scoring** (`analysis.score_source`) — trusted domains score
    high; unlisted HTTPS is low-trust → needs-review; non-HTTPS denied (Q9).
13. **Claim classification** — fact / interpretation / analogy / hypothesis (FR-015).
14. **Contradiction detection** — opposing evidence sets `edge.conflict_flag` and marks the
    node **needs-review** (FR-016/017); surfaced in the UI (orange) and gated at export.
15. **Live research provider** (`providers.LiveResearchProvider`) — wraps an injected
    `search_fn`, runs every result through scan → score → classify. Swap it in for offline
    mode with one constructor arg; verified end-to-end with a fake search in tests.

### Phase 4 — deeper exploration, persistence, projects, privacy

16. **Pursue / prune / re-anchor / undo** (FR-014/015) — pursue promotes a node to a new
    center and researches sub-possibilities (keeping `parent_graph_id` lineage); prune
    removes a branch; re-anchor returns to a prior center; undo restores via a graph-snapshot
    history stack. UI buttons in the evidence panel + an Undo control.
17. **Projects + persistence** (FR-022) — `Project` entity; `persistence.py` snapshots a
    graph + intent + paths to JSON and restores it (Save-project download in the UI).
18. **Version history** — `graph.version` bumps on mutation; undo history retains snapshots.
19. **Delete + no-train default** (FR-036, Art. XI) — `Project.train_opt_in` is **False** by
    default; deleting a project cascades to its sessions/graphs.
20. **Workspace/research separation** (FR-034) — private `workspace_notes` are **never** sent
    to the research query unless the user opts in (test-enforced with a spy provider).
21. **Team comments** (T065) — `Comment` entity + `/comments` endpoints.

## Offline mode caveat

Research grounding uses a **seeded AI-security corpus** (`providers.py`), not live web search.
So in this MVP most possibilities are honestly labeled **hypothesis** and a few are **sourced**
from the corpus — exactly the sourced-vs-hypothesis distinction the constitution requires. A
production build swaps `OfflineResearchProvider` for a live search/LLM provider implementing
the same `retrieve()` interface; nothing else changes.

## Layout

```
app/
├── backend/
│   ├── radicalgraph/
│   │   ├── models.py         # entities (data-model.md) + enums
│   │   ├── store.py          # session-local store (clarify Q6)
│   │   ├── audit.py          # append-only HMAC-chained log (Art. X)
│   │   ├── broker.py         # SENTINEL tool-broker (Art. VIII/XII/XIII/XIV)
│   │   ├── safety.py         # injection/concealment scanner (Phase 3, FR-032)
│   │   ├── analysis.py       # source scoring + claim classify + contradiction (Phase 3)
│   │   ├── providers.py      # offline + live research providers
│   │   ├── engines.py        # Intent/Possibility/Scorer/Synthesizer/Export
│   │   ├── orchestrator.py   # sequences PAIR + approval gate + audit
│   │   └── api.py            # FastAPI adapter (contracts/api.md)
│   ├── tests/                # pytest-style suite (US1–US3, broker, invariants)
│   ├── run_tests.py          # zero-dependency runner (no network needed)
│   └── requirements.txt
└── frontend/index.html       # three-panel UI
```

## Traceability (tasks.md → code)

| Task | Where |
|---|---|
| T010 prompt intake (FR-002) | orchestrator.create_session |
| T011 intent anchoring (FR-004/5) | engines.IntentEngine |
| T012 clarifying question (FR-006) | IntentEngine (thin-prompt path) |
| T013 approval gate (FR-007/Art. I) | orchestrator.expand raises IntentNotApproved |
| T020–T024 research + possibilities + evidence/hypothesis | providers + PossibilityEngine + GraphSynthesizer |
| T022/T027 distinctness gate (FR-011/SC-002) | DistinctnessNoveltyScorer |
| T023 confidence (Q7) | DistinctnessNoveltyScorer.confidence |
| T030–T032 graph + edge detail (FR-018/20) | frontend/index.html |
| T036 Markdown brief (FR-025/26) | engines.ExportService |
| T054/T056 audit + tool broker (Art. VIII/X) | audit.py, broker.py |

## Test summary

`38 passed, 0 failed` — Phase 1 (US1–US3, Art. II edge invariant, SC-002 ≥8 distinct, broker
matrix, audit-tamper) + Phase 2 (`test_exports.py`) + Phase 3 (`test_safety.py`: injection/
concealment scan, allow-list scoring, claim classification, contradiction → needs-review,
live-provider injection exclusion, orchestrator-with-live-provider). Run `python3 run_tests.py`.

## Not yet (next phases)

Pursue/prune/re-anchor + persistence + projects + auth + version history (Phase 4);
supply-chain CI gates, least-priv deploy, WORM backing, SLSA/cosign admission (Phase 5).
