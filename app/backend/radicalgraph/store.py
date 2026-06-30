"""Session-local store (clarify Q6) + Phase 4 projects, history, comments.

Single-process. Phase 4 adds: projects, a per-session current-graph pointer, an undo
history stack of graph snapshots, comments, and deletes. File persistence lives in
persistence.py; this stays in-memory.
"""
from __future__ import annotations
import copy
from .models import (PromptSession, AnchoredIntent, Graph, SavedPath, ExportArtifact,
                     Project, Comment)
from .audit import AuditLog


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
        self.history: dict[str, list[Graph]] = {}          # session_id -> undo stack
        self.audit = AuditLog()

    # adders
    def add_project(self, p: Project): self.projects[p.id] = p
    def add_session(self, s: PromptSession): self.sessions[s.id] = s
    def add_intent(self, i: AnchoredIntent): self.intents[i.session_id] = i
    def add_graph(self, g: Graph): self.graphs[g.id] = g
    def add_path(self, p: SavedPath): self.paths[p.id] = p
    def add_export(self, e: ExportArtifact): self.exports[e.id] = e
    def add_comment(self, c: Comment): self.comments[c.id] = c

    # current graph + history
    def set_current(self, session_id: str, graph_id: str):
        self.current_graph[session_id] = graph_id

    def graph_for_session(self, session_id: str) -> Graph | None:
        gid = self.current_graph.get(session_id)
        if gid:
            return self.graphs.get(gid)
        for g in self.graphs.values():
            if g.session_id == session_id:
                return g
        return None

    def push_history(self, session_id: str):
        """Snapshot the current graph so an op can be undone (FR-015)."""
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
        return g

    # deletes (FR-036)
    def delete_export(self, export_id: str) -> bool:
        return self.exports.pop(export_id, None) is not None

    def delete_project(self, project_id: str) -> bool:
        p = self.projects.get(project_id)
        if not p:
            return False
        from .models import now_iso
        p.deleted_at = now_iso()
        # cascade: drop sessions/graphs/paths/exports under this project
        sids = [s.id for s in self.sessions.values() if s.project_id == project_id]
        for sid in sids:
            self.intents.pop(sid, None)
            self.current_graph.pop(sid, None)
            self.history.pop(sid, None)
            for gid in [g.id for g in self.graphs.values() if g.session_id == sid]:
                self.graphs.pop(gid, None)
            self.sessions.pop(sid, None)
        return True
