"""Store: in-memory working set + optional Postgres-backed durability.

Single-process in-memory dicts remain the source of truth *within a running process* —
the whole orchestrator/engine layer reads and mutates these objects in place, and that
behavior is unchanged. This is deliberate: it's what the existing test suite exercises
with zero config (`Store()` with no `DATABASE_URL` set behaves exactly as it always has —
pure in-memory, no network, no new dependency required to run `run_tests.py`).

When the `DATABASE_URL` env var is set (Cloud Run production, pointed at Cloud SQL
Postgres), every `add_*` / `touch_*` call also writes through to Postgres via db.py, and
`_hydrate()` reads it all back when the process starts — so projects, sessions, intents,
graphs, saved paths, exports, and comments survive a restart/redeploy instead of vanishing
with the process (closing the gap flagged in clarify.md Q6 / plan.md's Postgres target).

Undo history (the pursue/prune snapshot stack) is intentionally NOT persisted — it's a
short-lived editing convenience scoped to one working session, not durable state worth
the extra write volume. Losing in-progress undo history across a restart is an accepted
tradeoff, not an oversight.
"""
from __future__ import annotations
import copy
from .models import (PromptSession, AnchoredIntent, Graph, SavedPath, ExportArtifact,
                     Project, Comment, to_dict, now_iso)
from .audit import AuditLog
from . import db
from . import codecs


class Store:
    def __init__(self):
        self.projects: dict[str, Project] = {}
        self.sessions: dict[str, PromptSession] = {}
        self.intents: dict[str, AnchoredIntent] = {}      # keyed by session_id
        self.graphs: dict[str, Graph] = {}
        self.paths: dict[str, SavedPath] = {}
        self.exports: dict[str, ExportArtifact] = {}
        self.comments: dict[str, Comment] = {}
        self.current_graph: dict[str, str] = {}            # session_id -> graph_id
        self.history: dict[str, list[Graph]] = {}          # session_id -> undo stack (not persisted)
        self.audit = AuditLog()
        if db.enabled():
            self._hydrate()

    # --- hydration from Postgres on startup ---
    def _hydrate(self):
        for row in db.load_all("project"):
            self.projects[row["id"]] = codecs.restore_project(row)
        for row in db.load_all("session"):
            self.sessions[row["id"]] = codecs.restore_session(row)
        for row in db.load_all("intent"):
            i = codecs.restore_intent(row)
            self.intents[i.session_id] = i
        for row in db.load_all("graph"):
            self.graphs[row["id"]] = codecs.restore_graph(row)
        for row in db.load_all("path"):
            self.paths[row["id"]] = codecs.restore_path(row)
        for row in db.load_all("export"):
            self.exports[row["id"]] = codecs.restore_export(row)
        for row in db.load_all("comment"):
            self.comments[row["id"]] = codecs.restore_comment(row)
        for row in db.load_all("current_graph"):
            self.current_graph[row["session_id"]] = row["graph_id"]

    # adders (write-through: in-memory + Postgres when enabled)
    def add_project(self, p: Project):
        self.projects[p.id] = p
        db.upsert("project", p.id, to_dict(p), owner_id=p.owner_id)

    def add_session(self, s: PromptSession):
        self.sessions[s.id] = s
        db.upsert("session", s.id, to_dict(s), owner_id=s.owner_id, session_id=s.id)

    def add_intent(self, i: AnchoredIntent):
        self.intents[i.session_id] = i
        db.upsert("intent", i.session_id, to_dict(i), session_id=i.session_id)

    def add_graph(self, g: Graph):
        self.graphs[g.id] = g
        db.upsert("graph", g.id, to_dict(g), session_id=g.session_id)

    def add_path(self, p: SavedPath):
        self.paths[p.id] = p
        db.upsert("path", p.id, to_dict(p))

    def add_export(self, e: ExportArtifact):
        self.exports[e.id] = e
        db.upsert("export", e.id, to_dict(e))

    def add_comment(self, c: Comment):
        self.comments[c.id] = c
        db.upsert("comment", c.id, to_dict(c))

    # explicit re-persist after in-place mutation of an already-added object.
    # (the in-memory object is mutated directly by orchestrator.py; these calls are
    # only needed to mirror that mutation into Postgres when DATABASE_URL is set.)
    def touch_session(self, s: PromptSession):
        db.upsert("session", s.id, to_dict(s), owner_id=s.owner_id, session_id=s.id)

    def touch_intent(self, i: AnchoredIntent):
        db.upsert("intent", i.session_id, to_dict(i), session_id=i.session_id)

    def touch_graph(self, g: Graph):
        db.upsert("graph", g.id, to_dict(g), session_id=g.session_id)

    def touch_project(self, p: Project):
        db.upsert("project", p.id, to_dict(p), owner_id=p.owner_id)

    # current graph + history
    def set_current(self, session_id: str, graph_id: str):
        self.current_graph[session_id] = graph_id
        db.upsert("current_graph", session_id, {"session_id": session_id, "graph_id": graph_id}, session_id=session_id)

    def graph_for_session(self, session_id: str) -> Graph | None:
        gid = self.current_graph.get(session_id)
        if gid:
            return self.graphs.get(gid)
        for g in self.graphs.values():
            if g.session_id == session_id:
                return g
        return None

    def push_history(self, session_id: str):
        """Snapshot the current graph so an op can be undone (FR-015). In-memory only."""
        g = self.graph_for_session(session_id)
        if g is not None:
            self.history.setdefault(session_id, []).append(copy.deepcopy(g))

    def pop_history(self, session_id: str) -> Graph | None:
        stack = self.history.get(session_id) or []
        if not stack:
            return None
        g = stack.pop()
        self.graphs[g.id] = g
        self.current_graph[session_id] = g.id
        db.upsert("graph", g.id, to_dict(g), session_id=g.session_id)
        db.upsert("current_graph", session_id, {"session_id": session_id, "graph_id": g.id}, session_id=session_id)
        return g

    # deletes (FR-036)
    def delete_export(self, export_id: str) -> bool:
        ok = self.exports.pop(export_id, None) is not None
        if ok:
            db.delete("export", export_id)
        return ok

    def delete_project(self, project_id: str) -> bool:
        p = self.projects.get(project_id)
        if not p:
            return False
        p.deleted_at = now_iso()
        db.upsert("project", p.id, to_dict(p), owner_id=p.owner_id)   # tombstone, not a hard delete
        # cascade: drop sessions/graphs/paths/exports under this project
        sids = [s.id for s in self.sessions.values() if s.project_id == project_id]
        for sid in sids:
            self.intents.pop(sid, None)
            db.delete("intent", sid)
            self.current_graph.pop(sid, None)
            db.delete("current_graph", sid)
            self.history.pop(sid, None)
            for gid in [g.id for g in self.graphs.values() if g.session_id == sid]:
                self.graphs.pop(gid, None)
                db.delete("graph", gid)
            self.sessions.pop(sid, None)
            db.delete("session", sid)
        return True
