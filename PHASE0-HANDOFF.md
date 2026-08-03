# RadicalGraph — Phase 0 Handoff (Honest & Inert)

**Date:** 2026-08-02 · **Branch:** `phase-0-honest` (3 commits, not pushed)
**Suites:** backend 92 passed / 0 failed (baseline 55) · frontend jsdom 130 / 0

---

## Correction to the previous handoff

The prior handoff claimed ST-0.1.1 was complete and the other nine sub-tasks were not
started. **In this repository, zero of the ten had been applied**, including ST-0.1.1.
That work only ever existed in a sandbox clone at `/home/user/workspace/radicalgraph`
which was never pushed. Its line numbers did not match this tree either (the confidence
status line was at 205, not 121), and the backend baseline was 55 tests, not 52.

Everything below was verified by execution against this repository — real HTTP requests
against a real uvicorn socket, real jsdom renders, and mutation-tested assertions — not
by reading source. Where something was checked only by inspection, it says so.

## Status

| Sub-task | Verdict |
|---|---|
| ST-0.1.1 innerHTML sinks | **DONE** |
| ST-0.1.2 CSP + security headers | **DONE** |
| ST-0.1.3 browser-level XSS corpus | **DONE** |
| ST-0.2.1 kill the confidence display | **DONE** |
| ST-0.2.2 nothing may present a direction as sourced | **PARTIAL** — see open channels |
| ST-0.3.1 loopback bind / fail closed | **DONE** |
| ST-0.3.2 edge-click copy | **DONE** |
| ST-0.3.3 retract unearned claims | **DONE** |
| ST-0.H.1 `WormFileSink` → `ChainedAuditLog` | **DONE** |
| ST-0.H.2 archive the unrun deploy workflow | **DONE** |

Read the commit messages for what changed and why; they carry the detail.

---

## ST-0.2.2: why it is PARTIAL

Seven verification rounds each found the sourced/unsourced split in a channel the
previous round had not checked: the bracketed marker → the prose beside it → the export
contract body → `node.status`/`confidence` on the wire → `node.type` → `node.ring`
(drawn as orbital radius, so the outer band was a picture of the unsourced directions)
→ model-authored prose on the live path.

All seven are closed. What remains is listed below, measured. The recurring defect was
never any individual leak — it was that each guard was scoped to a hardcoded field list,
a single page, or a single provider path. `tests/test_honesty.py` now enumerates the keys
actually present in a response rather than checking a list, and exercises both the offline
fixture path and the live synthesis path (through `synthesis.py`'s `post_fn` seam — no
network, no API key).

### Accepted residuals — deliberate, do not re-discover

**(a) Evidence presence is a full oracle, and is accepted.**
`edge.evidence_ids` and its length predict `NodeStatus` exactly. So do its restatements:
`"N evidence card(s)"`, the `## Sources` bullet vs `- (none)`, `compare`'s
`evidence_count`, and the UI detail line. This is an honest measurement of a real
quantity — the app genuinely retrieved a card for some directions and not others. A
Phase 0 that hides it would be lying in the other direction. Phase 1's provenance model
is what makes this meaningful rather than binary.

**(b) `GET /sessions/{sid}/snapshot` still carries `status` and `confidence`.**
Project restore reads them; `codecs.restore_graph` raises `KeyError` on a stripped
payload. Round-trip verified: 11 nodes, 10 edges, 2 paths, statuses and floats intact.
The field's removal rides with Phase 1's data-model work.

**(c) `edge.conflict_flag` can only be true where evidence exists**, so the UI's conflict
warning discloses evidence backing. Same class as (a). Unreachable in the offline corpus
(one card per key, so `detect_conflicts` never fires), therefore untested either way.

### Open channels — not closed, with what closing them needs

1. **`edge.rationale` on the live synthesis path.** `synthesis.SCHEMA` has the model emit
   `rationale` and `evidence_ids` in the same object, so a model can write "Building on
   the NIST finding that…" into prose that renders in the detail panel and in exported
   markdown. `SYSTEM_PROMPT` now instructs it not to reference sources or their absence —
   **a mitigation, not a guarantee.** Nothing validates the prose. Closing it means
   constraining or validating model output, which belongs with Phase 1.
   `why_pursue` *is* closed: it is the Phase 0 constant on every path.

2. **Array ordering, and therefore angular position.** `draw()` sets
   `ang = -90 + i*(360/others.length)`, so a node's angle is its index. The direction
   array is grouped by sourcedness on both paths today (offline because `_LENSES` lists
   keyed lenses last; live because `SYSTEM_PROMPT` introduces Ring 1 before Ring 2), so
   the drawing contains a contiguous arc that is exactly the evidence-backed set. It is
   recoverable from `evidence_ids`, i.e. channel (a) — but `layout_orbit` was justified on
   "order is already visible", which protects the derived field and leaves the ordering
   itself untouched. Fix: shuffle the direction array with a key independent of
   `evidence_ids` before it crosses the wire, or accept it explicitly as (a)-class.

3. **The snapshot exclusion is drawn wider than its own rationale.** `codecs.restore_graph`
   genuinely requires `node.status`, `node.type` and `edge.confidence` — they are no-default
   lookups. It does **not** require `source.quality_score` (`.get()`), `source.url`
   (`.get()`), or `source.trust_tag` (never read; dropped on restore regardless). So the
   snapshot hands a machine consumer a fabricated 0.85 and raw `example.org` fixtures that
   restore does not need. Narrowing it must keep the three fields above or the round-trip
   guards go red.

4. **CSP `script-src 'unsafe-inline'`.** The header ships and is verified on every response
   including unhandled 500s, but the page's own inline script block and its static
   `onclick=` attributes force `'unsafe-inline'`, so it provides no inline-script
   protection. `object-src 'none'`, `base-uri 'self'`, `frame-ancestors 'none'` and
   `form-action 'self'` are what is doing real work. Closing it means moving handlers to
   `addEventListener` and hashing or externalising the script block — Phase 1.

5. **The bind guard is entrypoint-shaped, not app-shaped.** It lives in `__main__`, so
   `uvicorn radicalgraph.api:app --host 0.0.0.0` invoked directly skips it. `run.sh` is
   hardcoded to loopback, so this is safe as written, but one edited flag on a laptop with
   `AUTH_DISABLED=1` in `.env` is a world-facing unauthenticated app. Documented in the
   module docstring rather than hidden.

---

## Highest-value follow-up (not Phase 0, found in passing)

**`app/backend/.env` is not in `.dockerignore`.** It contains `AUTH_DISABLED=1` alongside
live plaintext credentials (Tavily, Gemini, and an Anthropic `sk-ant-` key). It is mode
0600 and gitignored, so this is not a leak today — it stays out of the image only because
`deploy/Dockerfile` happens to `COPY app/backend/requirements.txt` and
`app/backend/radicalgraph` rather than `app/backend`. One broadened `COPY` bakes live API
keys plus `AUTH_DISABLED=1` into a 0.0.0.0-bound Cloud Run image — and the `__main__`
guard would then exit 2 and take the service down, so a self-inflicted outage on top of a
key leak. **Add `.env` to `.dockerignore`.**

## Also worth knowing

- **`run_tests.py` and `conftest.py` delete `RESEARCH_PROVIDER` and every API key**, so
  the default suite exercises only the offline fixture path. That is correct for
  hermeticity, and it is also why the live-path leaks survived five rounds. The live-path
  tests in `test_honesty.py` use `synthesis.py`'s `post_fn` seam to cover it without a
  network call. Keep that pattern when adding provider-sensitive tests.
- **Interpreter matters.** The documented runner is `python3`; on a 3.9 box the HTTP tests
  used to degrade to source-level string checks and still print PASS. The PEP 604 unions
  that caused it are fixed, and the fallbacks were removed so the tests now fail loudly
  instead of degrading. If you see `UNVERIFIED-BEHAVIOURALLY` in output, the wire is not
  actually being exercised.
- `deploy/Dockerfile` sets `ENV HOST=0.0.0.0`. It is load-bearing: without it the
  container binds loopback and Cloud Run's ingress cannot reach it. `deploy/service.yaml`
  mirrors it for readers, but `deploy.sh` uses `gcloud run deploy` and never applies that
  manifest, so the Dockerfile is what actually guarantees it.

## Phase 1 entry point

The scope decision carried through Phase 0 holds: the `confidence` field and the
`NodeStatus` enum stay in `models.py`. Phase 1 owns the `Evidence`/`Claim` content-addressed
entities, `sourced` as a derived property, span-level citations, and the quarantined
reader. Open channels 1–3 above should be folded into that work rather than patched
individually — they are all the same underlying gap, which is that the app has no real
provenance model yet.
