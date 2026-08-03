"""FastAPI adapter — implements contracts/api.md (thin layer over the orchestrator).

Run: uvicorn radicalgraph.api:app --reload --port 8000
The pure-Python core (orchestrator/engines/broker) carries the logic and is tested
independently, so the app's correctness does not depend on the web framework.

Every route below requires a verified Firebase/Google ID token (auth.get_current_user)
and enforces per-user ownership of sessions/projects — previously this API had no auth at
all, so any caller could read or act on any other user's session.
"""
from __future__ import annotations
import os
import sys
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, HTTPException, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel

from . import config   # loads .env before anything reads os.environ
from .orchestrator import (Orchestrator, IntentNotApproved, NeedsClarification,
                           NeedsApproval)
from .models import to_dict, ArtifactType
from . import persistence
from .auth import get_current_user, CurrentUser

app = FastAPI(title="RadicalGraph", version="0.1.0")
ORC = Orchestrator()   # single shared orchestrator; durability now comes from DATABASE_URL

# CORS: token-based auth (Bearer header, not cookies) so a permissive origin list carries
# no CSRF risk — but production should still set CORS_ORIGINS to the real frontend origin
# rather than relying on the "*" dev default.
_CORS_ORIGINS = [o.strip() for o in os.environ.get("CORS_ORIGINS", "*").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Security response headers. This app serves its own page from "/", so the CSP governs the frontend
# as well as the API. Baseline is `default-src 'self'; script-src 'self'; object-src 'none'`.
#
# What this policy actually buys today:
#   - default-src / connect-src / object-src / base-uri / frame-ancestors / frame-src / form-action
#     are real, enforced constraints. connect-src pins XHR+fetch to this origin plus the two Firebase
#     endpoints; frame-ancestors 'none' blocks framing; form-action 'self' stops an injected
#     <form action="https://evil"> from posting off-origin (form-action does NOT inherit from
#     default-src, so it has to be spelled out); frame-src 'none' blocks injected iframes.
#   - script-src's ORIGIN list ('self' + gstatic) is enforced, so an injected <script src="//evil">
#     is blocked.
#   - script-src 'unsafe-inline' gives ZERO inline-script protection. With that token present the
#     inline half of script-src is switched off entirely: any injected <script>…</script> or
#     javascript: URL runs. It is a documented Phase 0 hole, not a mitigation.
#   - style-src 'unsafe-inline' likewise means style-src is not protecting anything inline.
#
# Why the two 'unsafe-inline' tokens are still here (each is Phase 1 work to remove):
#   - script-src 'unsafe-inline' — app/frontend/index.html has 8 static onclick= attributes in
#     hand-written markup (signIn, signOut, analyze, approveExpand, doUndo, downloadSnapshot,
#     doExport, doCompare) plus one inline <script> block. Runtime-generated onclick attributes are
#     gone — Round 1 moved the dynamic handlers to onclick property assignment — but the 8 static
#     ones still need 'unsafe-inline' (or 'unsafe-hashes' + a hash each), and hashing the single
#     inline <script> block alone would not let the page run without also covering them. Phase 1:
#     move the 8 handlers to addEventListener and hash or externalise the script block, then drop
#     the token so the origin list is not the only thing script-src enforces.
#   - style-src 'unsafe-inline' — index.html has one inline <style> block plus inline style=""
#     attributes. Phase 1: extract to a served .css file, then drop the token.
#   - script-src https://www.gstatic.com — index.html loads the Firebase compat SDKs from gstatic.
#     Phase 1: vendor them locally, then drop the origin.
# Operators can replace the whole policy via CSP_POLICY (e.g. to allow their own Firebase authDomain
# frame); CSP_POLICY="" still drops the header entirely, but now logs a warning to stderr so the
# choice leaves a trace.
_CSP_DEFAULT = ("default-src 'self'; "
                "script-src 'self' https://www.gstatic.com 'unsafe-inline'; "
                "style-src 'self' 'unsafe-inline'; "
                "connect-src 'self' https://identitytoolkit.googleapis.com "
                "https://securetoken.googleapis.com; "
                "object-src 'none'; base-uri 'self'; frame-ancestors 'none'; "
                "frame-src 'none'; form-action 'self'")
_CSP = os.environ.get("CSP_POLICY", _CSP_DEFAULT).strip()
if os.environ.get("CSP_POLICY") is not None and not _CSP:
    print("WARNING: CSP_POLICY is set to an empty value — Content-Security-Policy header disabled.",
          file=sys.stderr, flush=True)


def _apply_security_headers(headers) -> None:
    """Set the four security headers on any response's header object."""
    if _CSP:
        headers["Content-Security-Policy"] = _CSP
    headers["X-Content-Type-Options"] = "nosniff"
    headers["X-Frame-Options"] = "DENY"
    headers["Referrer-Policy"] = "no-referrer"


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    _apply_security_headers(resp.headers)
    return resp


# An unhandled exception never comes back through the middleware above: Starlette builds the stack as
# ServerErrorMiddleware -> user middleware -> ExceptionMiddleware -> router, so the exception unwinds
# PAST security_headers and ServerErrorMiddleware (outermost) writes the 500 itself. Registering the
# Exception handler here is what puts it inside that outermost layer — it is the only hook that runs
# on that path — so the handler has to stamp the headers on its own response. Verified with curl
# against a live uvicorn server: a route that raises now returns the same four headers as a 200.
# The body is a fixed string; the traceback stays server-side (ServerErrorMiddleware re-raises after
# this response is sent, so uvicorn still logs it).
@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    resp = JSONResponse({"detail": "internal_server_error"}, status_code=500)
    _apply_security_headers(resp.headers)
    return resp


# Frontend dir is configurable (the container flattens the repo layout). Default = repo path.
_FRONTEND_DIR = Path(os.environ.get("FRONTEND_DIR",
                     str(Path(__file__).resolve().parents[2] / "frontend")))
_FRONTEND = _FRONTEND_DIR / "index.html"


# NOTE — the Optional[...] below is load-bearing, not style. `from __future__ import
# annotations` defers these to strings, but pydantic evaluates model annotations at class
# creation regardless, and the documented runner here (`python3` = 3.9) cannot evaluate the
# PEP 604 `str | None` form: importing this module raised
#   TypeError: Unable to evaluate type annotation 'str | None'
# That import failure is why the HTTP honesty tests silently fell back to source-level
# string checks and still reported PASS — four verification rounds asserted "the wire is
# clean" from grep, never from a response body. Do not rewrite these as `X | None` until
# the floor is 3.10 (or eval_type_backport is a hard dependency). `list[str]` is fine on
# 3.9 (PEP 585); only the `|` union is not.
class PromptIn(BaseModel):
    prompt: str
    project_id: Optional[str] = None


class AnchorEdit(BaseModel):
    summary: Optional[str] = None
    keywords: Optional[list[str]] = None
    approved_by_user: bool = True


class PathIn(BaseModel):
    node_sequence: list[str]
    note: Optional[str] = None


class ExportIn(BaseModel):
    session_id: str
    path_ids: list[str]
    artifact_type: str = "research_brief"
    format: str = "markdown"
    approved: bool = False
    acknowledge_clarifications: bool = False


class CompareIn(BaseModel):
    path_ids: list[str]


class ProjectIn(BaseModel):
    title: str = ""
    train_opt_in: bool = False


class CommentIn(BaseModel):
    target_id: str
    body: str


@app.get("/", response_class=HTMLResponse)
def index():
    if _FRONTEND.exists():
        return _FRONTEND.read_text()
    return "<h1>RadicalGraph API</h1><p>frontend/index.html not found.</p>"


@app.get("/config")
def config_status():
    """Which research providers are wired up. Reports names only, never key values."""
    return config.status()


# --- Projects ---
@app.post("/projects", status_code=201)
def create_project(body: ProjectIn, user: CurrentUser = Depends(get_current_user)):
    p = ORC.create_project(body.title, body.train_opt_in, owner_id=user.uid)
    return to_dict(p)


@app.get("/projects")
def list_projects(user: CurrentUser = Depends(get_current_user)):
    mine = [p for p in ORC.store.projects.values()
            if p.owner_id == user.uid and p.deleted_at is None]
    return {"projects": [to_dict(p) for p in mine]}


@app.delete("/projects/{pid}")
def delete_project(pid: str, user: CurrentUser = Depends(get_current_user)):
    _require_project_owner(pid, user)
    return {"deleted": ORC.delete_project(pid)}


# --- Sessions / PAIR loop ---
@app.post("/sessions", status_code=201)
def create_session(body: PromptIn, user: CurrentUser = Depends(get_current_user)):
    if body.project_id:
        _require_project_owner(body.project_id, user)
    s = ORC.create_session(body.prompt, body.project_id, owner_id=user.uid)
    return {"session_id": s.id, "status": s.status}


@app.post("/sessions/{sid}/anchor")
def anchor(sid: str, user: CurrentUser = Depends(get_current_user)):
    _require_session_owner(sid, user)
    return to_dict(ORC.anchor(sid))


@app.put("/sessions/{sid}/anchor")
def approve(sid: str, body: AnchorEdit, user: CurrentUser = Depends(get_current_user)):
    _require_session_owner(sid, user)
    try:
        return to_dict(ORC.approve_intent(sid, body.summary, body.keywords,
                                           body.approved_by_user))
    except ValueError as e:
        raise HTTPException(422, str(e))


@app.post("/sessions/{sid}/expand")
def expand(sid: str, user: CurrentUser = Depends(get_current_user)):
    _require_session_owner(sid, user)
    try:
        g = ORC.expand(sid)
    except IntentNotApproved:
        raise HTTPException(409, "intent_not_approved")
    return _wire_graph(g)


@app.get("/graphs/{gid}")
def get_graph(gid: str, user: CurrentUser = Depends(get_current_user)):
    g = ORC.store.graphs.get(gid)
    if not g:
        raise HTTPException(404, "graph_not_found")
    _require_session_owner(g.session_id, user)
    return _wire_graph(g)


@app.post("/graphs/{gid}/paths", status_code=201)
def save_path(gid: str, body: PathIn, user: CurrentUser = Depends(get_current_user)):
    g = ORC.store.graphs.get(gid)
    if not g:
        raise HTTPException(404, "graph_not_found")
    _require_session_owner(g.session_id, user)
    p = ORC.save_path(gid, body.node_sequence, body.note)
    return {"path_id": p.id}


@app.post("/exports", status_code=201)
def export(body: ExportIn, user: CurrentUser = Depends(get_current_user)):
    _require_session_owner(body.session_id, user)
    if not body.path_ids:
        raise HTTPException(422, "no path selected")
    try:
        atype = ArtifactType(body.artifact_type)
    except ValueError:
        raise HTTPException(422, "unknown artifact_type")
    try:
        art = ORC.export(body.session_id, body.path_ids[0], atype,
                         approved=body.approved,
                         acknowledge_clarifications=body.acknowledge_clarifications)
    except NeedsClarification as e:
        raise HTTPException(409, {"code": "clarification_required", "questions": e.questions})
    except NeedsApproval:
        raise HTTPException(409, {"code": "approval_required",
                                  "message": "implementation-ready artifact needs human approval (Art. IV)"})
    return {"export_id": art.id, "content": art.content,
            "approved_by_user": art.approved_by_user,
            "output_contract": art.output_contract}


@app.post("/compare")
def compare(body: CompareIn, user: CurrentUser = Depends(get_current_user)):
    for pid in body.path_ids:
        p = ORC.store.paths.get(pid)
        if p:
            g = ORC.store.graphs.get(p.graph_id)
            if g:
                _require_session_owner(g.session_id, user)
    return {"rows": ORC.compare(body.path_ids)}


# --- Phase 4: deeper exploration ---
@app.post("/sessions/{sid}/pursue/{nid}")
def pursue(sid: str, nid: str, user: CurrentUser = Depends(get_current_user)):
    _require_session_owner(sid, user)
    try:
        return _wire_graph(ORC.pursue(sid, nid))
    except KeyError:
        raise HTTPException(404, "node_not_found")


@app.post("/sessions/{sid}/prune/{nid}")
def prune(sid: str, nid: str, user: CurrentUser = Depends(get_current_user)):
    _require_session_owner(sid, user)
    return _wire_graph(ORC.prune(sid, nid))


@app.post("/sessions/{sid}/reanchor/{gid}")
def reanchor(sid: str, gid: str, user: CurrentUser = Depends(get_current_user)):
    _require_session_owner(sid, user)
    try:
        return _wire_graph(ORC.reanchor(sid, gid))
    except KeyError:
        raise HTTPException(404, "graph_not_found")


@app.post("/sessions/{sid}/undo")
def undo(sid: str, user: CurrentUser = Depends(get_current_user)):
    _require_session_owner(sid, user)
    g = ORC.undo(sid)
    if not g:
        raise HTTPException(409, "nothing_to_undo")
    return _wire_graph(g)


@app.get("/sessions/{sid}/snapshot")
def snapshot(sid: str, user: CurrentUser = Depends(get_current_user)):
    _require_session_owner(sid, user)
    g = ORC.store.graph_for_session(sid)
    if not g:
        raise HTTPException(404, "no_graph")
    intent = ORC.store.intents[sid]
    paths = [p for p in ORC.store.paths.values() if p.graph_id == g.id]
    return persistence.snapshot(intent, g, paths)


@app.post("/comments", status_code=201)
def add_comment(body: CommentIn, user: CurrentUser = Depends(get_current_user)):
    c = ORC.add_comment(body.target_id, body.body, author=user.uid)
    return to_dict(c)


@app.get("/comments/{target_id}")
def get_comments(target_id: str, user: CurrentUser = Depends(get_current_user)):
    return {"comments": [to_dict(c) for c in ORC.comments_for(target_id)]}


@app.delete("/exports/{eid}")
def delete_export(eid: str, user: CurrentUser = Depends(get_current_user)):
    return {"deleted": ORC.delete_export(eid)}


@app.get("/audit/verify")
def audit_verify(user: CurrentUser = Depends(get_current_user)):
    return {"chain_valid": ORC.store.audit.verify_chain(),
            "entries": len(ORC.store.audit.entries)}


def _wire_graph(g) -> dict:
    """Phase 0 wire-strip: serialize a Graph without the trust signals Phase 0 retracts.

    Phase 0's position is that EVERY direction is an unvalidated hypothesis. Anything on
    the wire that lets a client sort directions into validated / not contradicts that, so
    this function removes those signals from the response body. models.py deliberately
    KEEPS `confidence` and NodeStatus — this is the WIRE, not the model. Phase 1 earns
    them back through real provenance and the strip comes off then.

    What is removed, and why each one was a leak:

    * node/edge `status` + `confidence` — the fields that state the claim outright.
    * node `type` — a PERFECT oracle, not a structural label. engines.py:180 derives it
      from `sourced = bool(c.evidence_ids)`, the same predicate that picks NodeStatus, so
      wire type='hypothesis' <-> internal 'hypothesis' and wire type='adjacent' <->
      internal 'sourced' one-for-one. Stripping `status` while shipping `type` republished
      the same bit under another name. Collapsed here to exactly {"center", "direction"}.
      The frontend never reads any other value: all four uses compare against "center"
      (index.html colorKeyFor:217, draw()'s centre lookup:226 and its `!== "center"`
      filter:227, savePath()'s centre lookup:335). "direction" is deliberately NOT a
      NodeType member — every other NodeType name (adjacent / unknown / hypothesis) encodes
      a claim about whether evidence was found, so reusing one would re-assert that claim
      rather than withdraw it, and a value outside the enum cannot be read back as a
      model-level classification either.
    * evidence `confidence` and source `quality_score` — the fabricated 0.85 that
      test_honesty bans from every rendered export was still crossing HTTP on these two,
      because the previous strip walked only nodes and edges.
    * source `trust_tag` — a trust label ("research_untrusted") no UI site renders.
    * node `novelty_class` and `ring`. An earlier version of this docstring kept both and
      justified them as static `_LENSES` constants (engines.py:90-101) fixed before any
      evidence lookup. That is true of the OFFLINE path only. The app ships live
      (app/backend/.env sets RESEARCH_PROVIDER=live with a Gemini key, and run.sh installs
      python-dotenv), so config.provider_mode() returns "live" and orchestrator._build
      calls synthesis.propose_directions, where `_LENSES` is never consulted: SCHEMA
      requires the MODEL to emit `ring`, `novelty_class` AND `evidence_ids` in one object
      per direction, synthesis._validate copies all three, and orchestrator._as_candidate
      carries them onto the Candidate that engines.GraphSynthesizer turns into this node.
      Both fields are therefore chosen by the same actor, in the same breath, as the
      citation — exactly the property that made `type` an oracle — and SYSTEM_PROMPT steers
      the correlation ("Ring 2 = radical: contrarian, borrowed from another field, or a
      removed constraint" alongside "If nothing supports a direction, return an empty
      evidence_ids array"). Measured on a live-path graph — the real
      propose -> _validate -> _as_candidate -> synthesize chain with only the HTTP
      transport stubbed — reading the (ring, novelty_class) pair that the previous version
      of this function copied onto the wire verbatim: (1,'adjacent') -> ['sourced'],
      (2,'contrarian'|'speculative'|'surprising') -> ['hypothesis'], zero ambiguous pairs.
      Injective into NodeStatus, i.e. a full oracle.
      `novelty_class` is in any case an epistemic label about a direction, which Phase 0's
      "every direction is an unvalidated hypothesis" position retracts on its own.

    What is ADDED, because removing `ring` took the layout key with it:

    * node `layout_orbit` — 0 for the centre, otherwise 1 or 2, computed HERE from the
      node's position among the non-centre nodes of the array being returned: the k-th
      direction gets 1 + (k % 2). Its only input is that index. bool(evidence_ids) cannot
      move it, no field the model emits can move it, and the two orbits hold ceil(n/2) and
      floor(n/2) directions whatever their statuses are. The array ORDER is chosen upstream
      (on the live path, by the model's output order), but that order is already fully
      visible on the wire, so a fixed public function of it transmits no bit a client did
      not already have. The name is geometric on purpose: it is a drawing radius, not a
      novelty, depth or maturity claim. index.html's draw() reads it in place of `ring`.

    What is REDACTED rather than removed: source `url`. providers.py seeds a demo corpus
    under example.org; handing those out as citations is fabricated provenance. engines.py
    already substitutes on the export path and index.html re-implements the same check
    client-side, so the browser was safe but any non-UI consumer of GET /graphs/{gid} was
    not. This calls engines._render_source — the export path's own helper, imported rather
    than copied, so this boundary cannot drift from that one. Non-fixture URLs come back
    from it byte-for-byte, including hosts that merely contain the fixture name
    (example.org.evil.com is NOT redacted). No claim is made about index.html's separate
    client-side copy of the rule: that duplicate predates this and can still drift from
    both; Phase 1 deletes all of it along with the fixture corpus.

    What STAYS, and what was checked before keeping it (every surviving key was re-asked
    the same question: can the model, or bool(evidence_ids), move this value?):

    * node `id` / `label`; edge `id` / `source` / `target`. ids are uuid4. `label` is the
      direction itself and is model-authored on the live path — see the prose note below,
      which covers it.
    * edge `relationship` — Relationship.EXPANDS for every synthesized edge
      (engines.py:185); no model field reaches it.
    * edge `rationale` and `why_pursue` — kept, with a limit this function cannot fix and
      therefore states instead of hiding. Offline they are templated/constant (engines.py
      builds `rationale` from the lens name and sets `why_pursue` to the single literal
      engines.WHY_PURSUE). On the LIVE path both are model-authored prose emitted in the
      same object as `evidence_ids` — SCHEMA requires them, and synthesis._validate keeps a
      model-supplied `why_pursue`, falling back to the fixed WHY_PURSUE_FALLBACK only when
      the model omits it. Free text has no small value set to collapse onto, so nothing
      short of deleting a direction's own explanation bounds what those two sentences may
      say about sourcedness. Recorded as an open channel, not claimed clean.
    * edge `conflict_flag` — evidence-derived, never model-derived, and recomputable by any
      client from what it already holds: analysis.detect_conflicts is a pure function of
      each card's `supports` and `summary`, and both ship in evidence[]. So it carries no
      bit beyond evidence[] + `evidence_ids`, the accepted channel.
    * evidence `source_id` / `summary` / `claim_type` / `supports` and source `title` /
      `origin` come from retrieval (providers.py) before synthesis runs; the model never
      writes them.
    * source `injection_flag` is a security marker about retrieved content, not a grade of
      the evidence behind a direction, so it is not part of this retraction.
    * graph `id` / `session_id` / `version` / `parent_graph_id` / `created_at` — structural
      and per-graph, not per-direction, so they cannot sort directions at all.

    Not used by GET /sessions/{sid}/snapshot — that payload is a save/restore format built
    separately by persistence.snapshot(), which deliberately retains these fields because
    codecs.restore_graph raises KeyError on a stripped payload. Documented accepted residual.

    The body below is deliberately SELF-CONTAINED — literal wire values, and its one helper
    imported inside the function. test_honesty compiles this exact function out of api.py
    and execs it with only `to_dict` in scope, so what that test guards is the shipped body
    rather than a reimplementation of it; a module-level global referenced here would make
    the strip untestable in isolation.
    """
    # engines' own redaction, imported rather than copied: a second implementation is a
    # second thing to keep in sync, and the export path's version is already the one the
    # honesty suite pins.
    from radicalgraph.engines import _render_source

    d = to_dict(g)   # asdict-based, so this dict is a copy; mutating it cannot touch the model
    for item in (*d.get("nodes", []), *d.get("edges", [])):
        item.pop("status", None)
        item.pop("confidence", None)
    slot = 0
    for n in d.get("nodes", []):
        n.pop("novelty_class", None)
        n.pop("ring", None)
        # "center" is models.NodeType.CENTER.value and the literal index.html compares
        # against; every other node reports the single non-committal value.
        if n.get("type") == "center":
            n["layout_orbit"] = 0
        else:
            n["type"] = "direction"
            # Position in this array is the ONLY input. Nothing read here comes from the
            # node, the edge, the evidence, or the model.
            n["layout_orbit"] = 1 + (slot % 2)
            slot += 1
    for ev in d.get("evidence", []):
        ev.pop("confidence", None)
    for s in d.get("sources", []):
        s.pop("quality_score", None)
        s.pop("trust_tag", None)
        if s.get("url"):
            s["url"] = _render_source(s["url"])
    return d


def _require_session_owner(sid: str, user: CurrentUser):
    s = ORC.store.sessions.get(sid)
    if not s:
        raise HTTPException(404, "session_not_found")
    if s.owner_id is not None and s.owner_id != user.uid:
        raise HTTPException(403, "forbidden")


def _require_project_owner(pid: str, user: CurrentUser):
    p = ORC.store.projects.get(pid)
    if not p:
        raise HTTPException(404, "project_not_found")
    if p.owner_id is not None and p.owner_id != user.uid:
        raise HTTPException(403, "forbidden")
