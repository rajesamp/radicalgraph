"""FastAPI adapter — implements contracts/api.md (thin layer over the orchestrator).

Run: uvicorn radicalgraph.api:app --reload --port 8000
The pure-Python core (orchestrator/engines/broker) carries the logic and is tested
independently, so the app's correctness does not depend on the web framework.
"""
from __future__ import annotations
import os
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel

from .orchestrator import (Orchestrator, IntentNotApproved, NeedsClarification,
                           NeedsApproval)
from .models import to_dict, ArtifactType
from . import persistence

app = FastAPI(title="RadicalGraph", version="0.1.0")
ORC = Orchestrator()   # session-local, single-process (clarify Q6)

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


@app.get("/", response_class=HTMLResponse)
def index():
    if _FRONTEND.exists():
        return _FRONTEND.read_text()
    return "<h1>RadicalGraph API</h1><p>frontend/index.html not found.</p>"


@app.post("/sessions", status_code=201)
def create_session(body: PromptIn):
    s = ORC.create_session(body.prompt, body.project_id)
    return {"session_id": s.id, "status": s.status}


@app.post("/sessions/{sid}/anchor")
def anchor(sid: str):
    _require_session(sid)
    return to_dict(ORC.anchor(sid))


@app.put("/sessions/{sid}/anchor")
def approve(sid: str, body: AnchorEdit):
    _require_session(sid)
    try:
        return to_dict(ORC.approve_intent(sid, body.summary, body.keywords,
                                           body.approved_by_user))
    except ValueError as e:
        raise HTTPException(422, str(e))


@app.post("/sessions/{sid}/expand")
def expand(sid: str):
    _require_session(sid)
    try:
        g = ORC.expand(sid)
    except IntentNotApproved:
        raise HTTPException(409, "intent_not_approved")
    return to_dict(g)


@app.get("/graphs/{gid}")
def get_graph(gid: str):
    g = ORC.store.graphs.get(gid)
    if not g:
        raise HTTPException(404, "graph_not_found")
    return to_dict(g)


@app.post("/graphs/{gid}/paths", status_code=201)
def save_path(gid: str, body: PathIn):
    if gid not in ORC.store.graphs:
        raise HTTPException(404, "graph_not_found")
    p = ORC.save_path(gid, body.node_sequence, body.note)
    return {"path_id": p.id}


@app.post("/exports", status_code=201)
def export(body: ExportIn):
    _require_session(body.session_id)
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
def compare(body: CompareIn):
    return {"rows": ORC.compare(body.path_ids)}


# --- Phase 4: deeper exploration ---
class CommentIn(BaseModel):
    target_id: str
    body: str


@app.post("/sessions/{sid}/pursue/{nid}")
def pursue(sid: str, nid: str):
    _require_session(sid)
    try:
        return to_dict(ORC.pursue(sid, nid))
    except KeyError:
        raise HTTPException(404, "node_not_found")


@app.post("/sessions/{sid}/prune/{nid}")
def prune(sid: str, nid: str):
    _require_session(sid)
    return to_dict(ORC.prune(sid, nid))


@app.post("/sessions/{sid}/reanchor/{gid}")
def reanchor(sid: str, gid: str):
    _require_session(sid)
    try:
        return to_dict(ORC.reanchor(sid, gid))
    except KeyError:
        raise HTTPException(404, "graph_not_found")


@app.post("/sessions/{sid}/undo")
def undo(sid: str):
    _require_session(sid)
    g = ORC.undo(sid)
    if not g:
        raise HTTPException(409, "nothing_to_undo")
    return to_dict(g)


@app.get("/sessions/{sid}/snapshot")
def snapshot(sid: str):
    _require_session(sid)
    g = ORC.store.graph_for_session(sid)
    if not g:
        raise HTTPException(404, "no_graph")
    intent = ORC.store.intents[sid]
    paths = [p for p in ORC.store.paths.values() if p.graph_id == g.id]
    return persistence.snapshot(intent, g, paths)


@app.post("/comments", status_code=201)
def add_comment(body: CommentIn):
    c = ORC.add_comment(body.target_id, body.body)
    return to_dict(c)


@app.get("/comments/{target_id}")
def get_comments(target_id: str):
    return {"comments": [to_dict(c) for c in ORC.comments_for(target_id)]}


@app.delete("/exports/{eid}")
def delete_export(eid: str):
    return {"deleted": ORC.delete_export(eid)}


@app.get("/audit/verify")
def audit_verify():
    return {"chain_valid": ORC.store.audit.verify_chain(),
            "entries": len(ORC.store.audit.entries)}


def _require_session(sid: str):
    if sid not in ORC.store.sessions:
        raise HTTPException(404, "session_not_found")
