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
python3 run_tests.py          # 74 tests, stdlib only — no install needed (see "Test summary")
# optional web app (needs pip):
pip install -r requirements.txt
AUTH_DISABLED=1 uvicorn radicalgraph.api:app --port 8000   # local dev, no Firebase project needed
# then open http://localhost:8000
```

The browser UI (`app/frontend/index.html`) is served at `/`: left = prompt + intent
approval, center = the concept graph, right = evidence/rationale, bottom tray = saved paths
+ export. The pure-Python core runs without the web layer (see `run_tests.py`).

### Auth + persistence (added after the initial MVP)

The original MVP shipped with **no login and no real database** (clarify.md Q6's "session-
local only" default) — anyone hitting the API could read or act on anyone else's session,
and all state vanished on restart. That's closed now:

- **Google Sign-In (Firebase Auth)** — `radicalgraph/auth.py` verifies the ID token on every
  request; `app/frontend/index.html` adds a sign-in gate. Set `AUTH_DISABLED=1` for local dev
  without a Firebase project (never set it on a deployed instance).
- **Postgres persistence** — `radicalgraph/db.py` + `radicalgraph/codecs.py` write every
  session/intent/graph/project/path/export/comment through to Postgres when `DATABASE_URL`
  is set (Cloud SQL in production), and hydrate the in-memory `Store` from it on startup. With
  `DATABASE_URL` unset, `Store` behaves exactly as before — pure in-memory, zero new
  dependency — so `run_tests.py` still needs nothing beyond the standard library.
- **Ownership scoping** — every session/project is stamped with the creating user's Firebase
  `uid`; `api.py` 403s any cross-user access.
- See `deploy/README.md`'s "One-time setup for auth + persistence" section for the Cloud SQL
  instance, Secret Manager, and Firebase console steps this needs (all require your own
  authenticated `gcloud`/Firebase console access, not something run from this sandbox).

## What works (MVP)

1. **Prompt** → session, prompt stored verbatim, treated as untrusted.
2. **Analyze** → anchored intent: one-line summary + 3–7 keywords + assumptions/ambiguities;
   thin prompts get a clarifying question instead of a fabricated answer.
3. **Approval gate** → expansion is blocked until the user approves the intent (Art. I).
4. **Iterate** → ≥8 distinct researched possibilities, first/second ring, each with rationale
   and "why pursue". Every non-center direction is presented as a **hypothesis** — the node
   pill, the graph legend and the exports all say so, and the evidence panel shows the count
   of attached evidence cards. No status, trust band or score is displayed anywhere.
   `GraphNode.confidence` and `GraphEdge.confidence` are still computed on the backend model
   (Phase 1 owns that data model) but are not surfaced in the UI, in any export, or in the
   graph API body — `api._wire_graph` pops `status` and `confidence` off every node and edge
   before the response is serialized (see "Offline mode caveat").
5. **Refine** → save a path, export a Markdown **research brief** with the full output contract
   (prompt, intent, path, evidence, open questions, risks, next step, source URLs, evidence
   status). The contract key is still named `confidence_labels` for contract stability, but it
   carries no scalar — each entry reads `<label>: hypothesis — N evidence card(s)` and renders
   under an `## Evidence status` heading.
6. **Security spine** — SENTINEL tool-broker (M0–M4 verdicts, default-deny, Rule of Two,
   metadata-egress block, injection-override block, output DLP, MCP delta quarantine) +
   HMAC-chained audit log.

### Phase 2 — spec export & review gates (US4)

7. **Multi-artifact export** — research brief, **feature spec**, product epic, experiment
   plan, reading list, implementation backlog — all from the same selected path, each with
   the full output contract (FR-026/028).
8. **Pre-export clarifying questions** (FR-027) — every export that selects a direction (and
   any export under an unresolved intent) returns blocking questions first; the API replies
   `409 clarification_required`. Acknowledge to proceed. Phase 0 made the gate
   **unconditional**: firing it only on all-hypothesis paths made it a sourcedness oracle, since
   a caller could read 201-vs-409 to learn which directions were validated.
9. **Human approval checkpoint** (Art. IV) — implementation-ready artifacts (feature spec,
   product epic, impl. backlog) require explicit approval; the API replies `409
   approval_required` until `approved=true`.
10. **Compare mode** — side-by-side summary of saved paths. `Orchestrator.compare()` returns
    one row per path with `path_id`, `labels`, `hypothesis` (the number of selected non-center
    nodes, all of which are hypotheses) and `evidence_count`. `avg_confidence` and `sourced`
    were removed in Phase 0.

### Phase 3 — research quality & safety hardening

11. **Injection/concealment scanner** (`safety.py`) — flags hidden Unicode-tag chars,
    zero-width chars, bidi overrides, HTML-comment-concealed text, and instruction markers;
    flagged research content is **excluded from instruction context** and audited (FR-032).
12. **Source allow-list + quality scoring** (`analysis.score_source`) — trusted domains score
    high; unlisted HTTPS is low-trust → needs-review; non-HTTPS denied (Q9).
13. **Claim classification** — fact / interpretation / analogy / hypothesis (FR-015).
14. **Contradiction detection** — opposing evidence sets `edge.conflict_flag` and sets the
    node's backend status to **needs-review** (FR-016/017). Phase 0 does not colour nodes by
    status, so that status is not visible in the graph; the conflict surfaces as an orange
    "⚠ Conflicting evidence" line in the evidence panel. The separate needs-review clarify
    question is gone — `NEEDS_REVIEW` is only reachable for a node that *has* evidence, so a
    question fired only for it leaked status by its absence. The caveat is now folded into the
    unconditional pre-export question (item 8); only its selectivity was removed.
15. **Live research provider** (`providers.LiveResearchProvider`) — wraps an injected
    `search_fn`, runs every result through scan → score → classify. `orchestrator` selects it
    when `RESEARCH_PROVIDER=live` and a synthesis key is set, wiring in `search_backends.py`
    (Tavily + Wikipedia) through `research_cache.py`. The *provider* is verified end-to-end
    with a fake search in `test_safety.py`; the live backends behind it are not — see
    "Not yet".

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

Research grounding **defaults** to a seeded AI-security corpus (`providers.py`), not live web
search, and the corpus URLs are RFC-2606 `example.*` fixtures rather than documents — the
evidence panel labels them as such. `RESEARCH_PROVIDER=live` plus a synthesis key swaps in
`LiveResearchProvider` (see `config.py`/`search_backends.py`); with no key configured it falls
back to offline, so clone-and-run still needs no signup.

Nothing offline earns a provenance claim, so Phase 0 presents **every** non-center direction as
a **hypothesis** whether or not a corpus card is attached. The sourced-vs-hypothesis split is
still computed and still lives on the backend model (`NodeStatus`, `GraphNode.confidence`) —
Phase 0 retracts the *display* of unearned trust, not the data model. It is shown nowhere in
the UI, appears in no export, and no longer crosses the wire: `api._wire_graph` strips `status`
and `confidence` from every node and edge on all six graph-returning routes, the same
model-vs-wire split `/compare` already applied when it dropped `avg_confidence` and `sourced`.
The one deliberate exception is `GET /sessions/{sid}/snapshot`, which is a save/restore format
rather than a display payload and keeps both fields so project restore round-trips. Displaying
a real sourced-vs-hypothesis distinction waits on Phase 1 provenance.

## Layout

```
app/
├── backend/
│   ├── radicalgraph/
│   │   ├── models.py         # entities (data-model.md) + enums
│   │   ├── store.py          # in-memory working set + optional Postgres write-through
│   │   ├── db.py             # generic Postgres table (no-op unless DATABASE_URL is set)
│   │   ├── codecs.py         # dict -> dataclass restore for every entity (DB hydration)
│   │   ├── auth.py           # Firebase/Google ID token verification
│   │   ├── audit.py          # append-only HMAC-chained log (Art. X)
│   │   ├── broker.py         # SENTINEL tool-broker (Art. VIII/XII/XIII/XIV)
│   │   ├── safety.py         # injection/concealment scanner (Phase 3, FR-032)
│   │   ├── analysis.py       # source scoring + claim classify + contradiction (Phase 3)
│   │   ├── providers.py      # offline + live research providers
│   │   ├── config.py         # .env loading + RESEARCH_PROVIDER / key selection
│   │   ├── search_backends.py# Tavily + Wikipedia composite search_fn (live mode)
│   │   ├── synthesis.py      # LLM synthesis of search hits into directions (live mode)
│   │   ├── research_cache.py # on-disk cache wrapping the live search_fn
│   │   ├── engines.py        # Intent/Possibility/Scorer/Synthesizer/Export
│   │   ├── orchestrator.py   # sequences PAIR + approval gate + audit
│   │   └── api.py            # FastAPI adapter (contracts/api.md) + auth/ownership + CORS
│   │                         #   + _wire_graph (Phase 0 status/confidence strip)
│   ├── tests/                # pytest-style suite (US1–US3, broker, invariants, auth, DB, honesty)
│   ├── conftest.py           # scrubs a developer's .env out of the test environment
│   ├── run_tests.py          # zero-dependency runner (no network needed)
│   └── requirements.txt
└── frontend/
    ├── index.html            # three-panel UI
    └── tests/                # Node + jsdom XSS/escaping suite (`npm test`)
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
| T023 confidence (Q7) | DistinctnessNoveltyScorer.confidence (computed; stripped from the graph API body and displayed nowhere in Phase 0) |
| T030–T032 graph + edge detail (FR-018/20) | frontend/index.html |
| T036 Markdown brief (FR-025/26) | engines.ExportService |
| T054/T056 audit + tool broker (Art. VIII/X) | audit.py, broker.py |

## Test summary

Every number below is a **point-in-time observation** taken 2026-08-02 19:27 CDT while the
Phase 0 "Honest & Inert" work was still landing. Re-run before trusting it.

`python3 run_tests.py` (stdlib-only) collects **74** tests and at that moment reported
**69 passed, 5 failed** — Phase 1 (US1–US3, Art. II edge invariant, SC-002 ≥8 distinct, broker
matrix, audit-tamper) + Phase 2 (`test_exports.py`) + Phase 3 (`test_safety.py`) + Phase 4
(`test_phase4.py`) + Phase 6 validation (`test_validation.py`) + Phase 0 honesty/XSS
(`test_honesty.py`). The 5 failures are all the same known regression, not five separate bugs:
`ExportService.clarify` now raises `NeedsClarification` on **every** export that selects a
direction (removing the sourcedness oracle — a status-gated question let a caller enumerate
which directions were validated by reading 201 vs 409), and these five tests
(`test_exports.py` ×4, `test_pair_loop::test_export_brief_has_output_contract`) still export
without acknowledging clarifications. The tests are stale against the new gate; the gate is
the intended behaviour.

One further caveat on the count: under the **system** `python3` (3.9.7)
`test_honesty::test_security_headers_on_200_and_on_unhandled_exception` cannot import the
FastAPI app — 3.9 cannot evaluate the PEP-604 `str | None` annotation in `api.py`'s pydantic
models — so it self-reports `UNVERIFIED-BEHAVIOURALLY` and falls back to source-level
assertions while still counting as a pass. It runs behaviourally under the repo venv
(`app/backend/.venv`, Python 3.14.6), which reports the same 69/5. A bare pass count is not the
same as a behavioural verification.

Two additional suites — `tests/test_persistence_db.py` (Postgres write-through/hydration) and
`tests/test_auth.py` (ownership enforcement) — need `sqlalchemy`/`fastapi` and are picked up by
real `pytest`, not the stdlib runner. Both now **run and pass** (`8 passed`) under the repo
venv, which has pytest 9.1.1 / SQLAlchemy 2.0.51 / fastapi 0.139.0 installed. That exercises
sqlite and `dependency_overrides` stand-ins only — see "Not yet" for what remains unverified.

The frontend has its own suite: `cd app/frontend/tests && npm test` (Node's built-in test
runner against jsdom) reports **106 passed, 0 failed** — XSS/escaping coverage for every
server-controlled string the UI renders.

## Not yet

Auth + Postgres persistence landed (see "Auth + persistence" above) but are **unverified
against a real Firebase project / real Cloud SQL instance** — only sqlite-emulated and
dependency-override tests have run so far; do a real end-to-end check before trusting this
in production. `LiveResearchProvider` is no longer just an interface — `orchestrator` selects it
when `RESEARCH_PROVIDER=live` and a synthesis key is present — but **live mode is not covered by
the test suite**: `run_tests.py` and `conftest.py` both force `RADICALGRAPH_NO_NETWORK=1`, and the
only provider test injects a fake `search_fn` (`test_safety.py`). There are no tests for
`search_backends.py`, `synthesis.py`, or `research_cache.py`; treat live mode as unverified until
someone runs it against the real APIs. Still open: Dockerfile digest pins (both base images are
floating tags — `python:3.12-slim-bookworm` and `gcr.io/distroless/python3-debian12:nonroot` — and
no CI job enforces a pin; `.github/workflows/` is empty, the Cloud Run workflow having been moved
to `deploy/archived-workflows/`), SC-004/SC-006 user-study validation, and any user-facing
confidence/trust signal (Phase 0 removed the fabricated one; a real one needs Phase 1 provenance).
