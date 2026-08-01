# RadicalGraph — Handover to next AI client (Claude Code CLI or equivalent)

## 0. SESSION 3 UPDATE (2026-07-11, Claude Code CLI on user's Mac) — READ FIRST, supersedes everything below

### Environment (changed from session 2!)
This session ran on the user's actual Mac via Claude Code CLI — **PyPI and network access WORK here** (unlike the Cowork sandbox of sessions 1–2). A venv exists at `app/backend/.venv` with fastapi/uvicorn/pydantic installed. To run the app:

```bash
cd ~/Downloads/radicalgraph/app/backend
source .venv/bin/activate
AUTH_DISABLED=1 uvicorn radicalgraph.api:app --port 8000
# open http://localhost:8000
```

### What was done this session (all VERIFIED live in browser, all still UNCOMMITTED)

1. **Fixed the session-2 blocker (Firebase gate)** — `app/frontend/index.html`: added else-branch after the `FIREBASE_CONFIGURED` check. When `FIREBASE_CONFIG` is `REPLACE_ME`: hide `#authBox`, hide `#signedOutNotice`, show `#appGrid`. Local mode now loads with zero auth. Verified: full PAIR loop works (prompt → analyze → anchor → approve → expand → graph).
2. **Fixed a real CSS grid layout bug** — `.center` and `.right` had no explicit `grid-column`/`grid-row`, browser auto-placement swapped them: the graph was rendering inside the narrow 320px right column while the 660px center sat empty (this was the "graph too small" complaint). Fix: explicit `grid-column`/`grid-row` on `.left`, `.center`, `.right`, `.tray` (index.html style block).
3. **3D graph redesign** — rewrote `draw()` in index.html: radial-gradient "glossy sphere" fills per node status color, feGaussianBlur glow filters (`nodeGlow`, `centerGlow`), curved quadratic-bezier edges with per-edge linear gradients (accent→node color, width/opacity ∝ confidence), dynamic canvas sizing from container rect (was hardcoded 760×560), pulsing center orb, idle drift animation per node, spring-scale on hover, stroke-outlined labels (`paint-order:stroke`) for legibility. Helper additions: `PALETTE` object, `shade()`, `colorKeyFor()`. Node click → evidence panel verified still working.
4. **gitignore** — added `.venv/` and `*.db`.

### Direction change (user decision this session): the product vision

User articulated their real intent: **search-first divergent research tool** — type a topic, LLM+web research (wiki/papers/engineering blogs) renders as an explorable graph; click any node to recursively dive into that perspective. "Extended LLM wiki / second brain." The offline seeded corpus is a placeholder; live research is the product.

**Key discovery: Google OKF (Open Knowledge Format)** — announced by Google Cloud 2026-06-12 (after model cutoffs; WebSearch for it). Spec: github.com/GoogleCloudPlatform/knowledge-catalog → okf/SPEC.md. It formalizes exactly this "LLM-wiki pattern": bundle = directory of markdown concept docs with YAML frontmatter (`type` required; `title`/`description`/`tags`/`timestamp`/`resource` recommended), markdown links = graph edges, `index.md` TOC, `log.md` dated history. User wants OKF integrated wherever it aligns. NOTE: user corrected the AI when it guessed OKF meant Knowledge Graph API — OKF = Open Knowledge Format; verify via web search before discussing, it postdates model cutoffs.

### The agreed implementation plan (user has NOT yet said "go" — confirm before starting)

- **Phase 0 (½ day)**: commit ALL uncommitted work (sessions 1+2+3); run `pytest` in the venv — `test_auth.py` / `test_persistence_db.py` have STILL never executed; add `.env` support (python-dotenv): `ANTHROPIC_API_KEY`, `EXA_API_KEY`, `RESEARCH_PROVIDER=offline|live`. No keys → offline corpus (current behavior) so clone-and-run needs no signup.
- **Phase 1 (2–3 days, core)**: implement `LiveResearchProvider` in `providers.py` as source chain: Exa or Tavily (blogs/papers; Exa ~$10/1k, Tavily free 1k/mo) + Wikipedia REST API (free, keyless) + Claude Haiku synthesis → 10 nodes with real evidence + source URLs into existing `Evidence` dataclass (evidence panel already renders it). New `research_cache.py`: SQLite cache keyed (source, query_hash), TTL ~7d, reuse `db.py` machinery.
- **Phase 2 (1 day)**: recursive dive — `Pursue` triggers fresh live research scoped to node label + parent context; breadcrumb trail UI; depth cap 5; per-session cost counter in header.
- **Phase 3 (2 days)**: **OKF read/write** — brain persists as OKF bundle on disk (concept doc per node, pursue/prune decisions → `log.md`, git-versionable, Obsidian-compatible); "Open OKF bundle" → parse frontmatter+links → render in 3D graph → explore outward from any concept. Positioning: plausibly the FIRST interactive OKF visualizer (standard is weeks old) — timing arbitrage on Google's announcement.
- **Phase 4 (1 day)**: ship — slim requirements.txt (drop firebase-admin, psycopg2-binary; add anthropic, httpx, python-dotenv), root Dockerfile + compose.yaml (SQLite named volume; do NOT compose in Postgres — never tested), install.sh + run.sh, README rewrite: three install tiers + "add keys to unlock live mode" + OKF explorer headline + demo GIF at top.
- Execution order: **0 → 1 → 2 → 4 → 3** (ship wow first, retention second). Google Knowledge Graph API demoted to optional (entity dedupe only).

### Task list for next session (in order)

1. Ask user: "go on Phase 0?" — then commit everything (suggested msg: "local-first: fix Firebase gate + grid layout, 3D graph redesign, auth/persistence from sessions 1-2")
2. `pip install pytest sqlalchemy` into `.venv`, run `pytest` — debug test_auth.py / test_persistence_db.py (never run; treat as unverified logic)
3. Phase 0 remainder → Phase 1 per plan above
4. User may keep tweaking UI — verify via Browser pane screenshots; user watches live

### Still true / unresolved

- ALL work from sessions 1, 2, 3 is uncommitted in `~/Downloads/radicalgraph` (branch main, base 89bff97). `git status` shows ~11 modified + 7 untracked.
- 52/52 zero-dep tests pass (`python3 app/backend/run_tests.py`) — last verified session 2; re-verify after any engine change.
- Audit log not durable (in-memory HMAC key, `WormFileSink` exists unwired) — Article X gap, matters only if ever deployed.
- Firebase/Google sign-in code still present but dormant (index.html else-branch + auth.py). User confirmed local mode must not require sign-in. Rip out vs leave dormant: asked, not yet answered.
- deploy/ dir (Dockerfile digest TODOs, service.yaml, Cloud Run docs) is legacy — archive in Phase 4, don't delete without asking.
- User's stated ambition: "squeeze the best juice, worth more than diamond" — product-grade outcome wanted, not a toy. Positioning advice given: divergence engine ("the third search"), provenance as product, local-first trust moat, OKF first-mover.

### Session hygiene notes for next agent

- User runs Claude Code CLI with plugins: caveman mode (terse responses), turn-token-status (ctx panel), inference-tech (audit line). Honor them.
- User's shell cwd is an unrelated IaC repo (`~/Documents/ajsamslive-iac/claudeWorkplace`) — radicalgraph lives at `~/Downloads/radicalgraph`. Don't mix the repos.
- Verify UI via Browser pane (`preview_start` → http://localhost:8000).
- Kill test servers when done: `pkill -f "uvicorn radicalgraph.api:app"`.
- User switches models mid-session (/model); occasionally asks for nonexistent models (e.g. "gpt56_sol_thinking") — clarify and continue.

---

## 1. SESSION 2 UPDATE (2026-07-11, Cowork) — historical; superseded above where in conflict

Direction change (user decision): the Cloud Run / Firebase / Cloud SQL deployment plan (sections 2–4 below) is abandoned. New goal: a local, non-cloud webapp, shared as a GitHub repo that any user can clone and run.

Agreed distribution plan (three tiers in README):

1. `./install.sh && ./run.sh` — install script (venv + pip + SQLite init), easiest path
2. `docker compose up` — single container, SQLite in a named volume (do not compose in Postgres; that code path was never tested)
3. Manual: venv + `pip install` + uvicorn — documented fallback

Auth/DB for local mode: `AUTH_DISABLED=1` by default (each user runs their own instance); SQLite via `DATABASE_URL=sqlite:///radicalgraph.db` for persistence (the only DB path actually exercised by tests). Firebase/psycopg2 to be dropped from requirements.txt.

~~Blocker: index.html permanently hides app when Firebase isn't configured~~ — **FIXED in session 3.**

## 2. What changed in SESSION 1 (all still uncommitted)

New files:

- `app/backend/radicalgraph/db.py` — generic Postgres/SQLite key-value write-through table; no-op unless `DATABASE_URL` set.
- `app/backend/radicalgraph/codecs.py` — dict → dataclass restore functions for every entity type.
- `app/backend/radicalgraph/auth.py` — Firebase ID-token verification; `AUTH_DISABLED=1` dev bypass.
- `app/backend/tests/test_persistence_db.py` — DB round-trip tests (sqlite stand-in). NEVER RUN.
- `app/backend/tests/test_auth.py` — ownership-enforcement tests via dependency_overrides. NEVER RUN.
- `app/backend/conftest.py`

Modified: `models.py` (owner_id, User dataclass), `store.py` (write-through + touch_* methods), `orchestrator.py` (owner_id params, touch_* calls after in-place mutations), `persistence.py` (delegates to codecs), `api.py` (auth Depends on every route, ownership 403 checks, CORS via CORS_ORIGINS, /projects routes), `requirements.txt` (+sqlalchemy/psycopg2/firebase-admin), `deploy/*` (env vars, Cloud SQL annotation, setup docs), `app/README.md`.

Design decisions (context, don't re-litigate): Google OAuth via Firebase chosen for the (now-abandoned) cloud path; write-through JSON-blob table over relational schema (avoids rewriting tested engine layer; `DATABASE_URL` unset = pure in-memory, zero risk to 52-test suite); undo history intentionally not persisted; Postgres branch of db.py never tested against real Postgres (sqlite only).

## 3. Known gaps (pre-existing)

- No live research provider — `OfflineResearchProvider` seeded corpus only; `LiveResearchProvider` is an empty interface. **This is now the main build target (Phase 1).**
- Audit log not durable (see session 3 notes).
- Dockerfile digest-pin TODOs (legacy deploy path, archive in Phase 4).

## 4. Repo facts

- GitHub: `rajesamp/radicalgraph`; local clone `~/Downloads/radicalgraph`; branch `main`; base commit `89bff97`.
- Spec Kit-driven FastAPI backend (`app/backend/radicalgraph/`) + single-file frontend (`app/frontend/index.html`, served by the API).
- Zero-dep test suite: `python3 app/backend/run_tests.py` (52 tests). Pytest suite needs fastapi+sqlalchemy installed.
- The repo-root `index.html` is a separate static GitHub Pages demo — not the app.
