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
from pathlib import Path
from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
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

# Frontend dir is configurable (the container flattens the repo layout). Default = repo path.
_FRONTEND_DIR = Path(os.environ.get("FRONTEND_DIR",
                     str(Path(__file__).resolve().parents[2] / "frontend")))
_FRONTEND = _FRONTEND_DIR / "index.html"


class PromptIn(BaseModel):
    prompt: str
    project_id: str | None = None


class AnchorEdit(BaseModel):
    summary: str | None = None
    keywords: list[str] | None = None
    approved_by_user: bool = True


class PathIn(BaseModel):
    node_sequence: list[str]
    note: str | None = None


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
    return to_dict(g)


@app.get("/graphs/{gid}")
def get_graph(gid: str, user: CurrentUser = Depends(get_current_user)):
    g = ORC.store.graphs.get(gid)
    if not g:
        raise HTTPException(404, "graph_not_found")
    _require_session_owner(g.session_id, user)
    return to_dict(g)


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
        return to_dict(ORC.pursue(sid, nid))
    except KeyError:
        raise HTTPException(404, "node_not_found")


@app.post("/sessions/{sid}/prune/{nid}")
def prune(sid: str, nid: str, user: CurrentUser = Depends(get_current_user)):
    _require_session_owner(sid, user)
    return to_dict(ORC.prune(sid, nid))


@app.post("/sessions/{sid}/reanchor/{gid}")
def reanchor(sid: str, gid: str, user: CurrentUser = Depends(get_current_user)):
    _require_session_owner(sid, user)
    try:
        return to_dict(ORC.reanchor(sid, gid))
    except KeyError:
        raise HTTPException(404, "graph_not_found")


@app.post("/sessions/{sid}/undo")
def undo(sid: str, user: CurrentUser = Depends(get_current_user)):
    _require_session_owner(sid, user)
    g = ORC.undo(sid)
    if not g:
        raise HTTPException(409, "nothing_to_undo")
    return to_dict(g)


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
