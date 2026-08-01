"""dict -> dataclass restore functions for every persisted entity type.

`models.to_dict()` already handles the dataclass -> JSON-able-dict direction generically.
The reverse direction needs per-type knowledge (which fields are enums, which are nested
lists of other dataclasses), so it lives here, one function per entity. This was
originally only written for AnchoredIntent/Graph/SavedPath inside persistence.py (for the
project-download snapshot feature); it's generalized here so db.py's Postgres-backed
Store can rehydrate every entity kind on process start, and persistence.py now delegates
to these same functions instead of duplicating the logic.
"""
from __future__ import annotations
from .models import (PromptSession, AnchoredIntent, Graph, GraphNode, GraphEdge,
                     EvidenceCard, ResearchSource, SavedPath, ExportArtifact, Project,
                     Comment, User, NodeType, NodeStatus, NoveltyClass, Relationship,
                     ClaimType, ArtifactType, TrustTag)


def restore_user(d: dict) -> User:
    return User(uid=d["uid"], email=d.get("email"),
                created_at=d.get("created_at"), last_login_at=d.get("last_login_at"))


def restore_session(d: dict) -> PromptSession:
    return PromptSession(
        raw_prompt=d["raw_prompt"], id=d["id"], project_id=d.get("project_id"),
        owner_id=d.get("owner_id"), detected_domain=d.get("detected_domain"),
        risk_markers=d.get("risk_markers", []),
        trust_tag=TrustTag(d.get("trust_tag", TrustTag.USER.value)),
        status=d.get("status", "intake"),
        workspace_notes=d.get("workspace_notes", []),
        created_at=d.get("created_at"))


def restore_intent(d: dict) -> AnchoredIntent:
    return AnchoredIntent(
        session_id=d["session_id"], summary=d["summary"], keywords=d["keywords"],
        id=d["id"], assumptions=d.get("assumptions", []),
        ambiguities=d.get("ambiguities", []), confidence=d.get("confidence", 0.0),
        clarifying_question=d.get("clarifying_question"),
        approved_by_user=d.get("approved_by_user", False),
        edited_by_user=d.get("edited_by_user", False))


def restore_graph(g: dict) -> Graph:
    graph = Graph(session_id=g["session_id"], id=g["id"], version=g.get("version", 1),
                  parent_graph_id=g.get("parent_graph_id"), created_at=g.get("created_at"))
    graph.nodes = [GraphNode(label=n["label"], type=NodeType(n["type"]), ring=n["ring"],
                             id=n["id"], novelty_class=(NoveltyClass(n["novelty_class"])
                             if n.get("novelty_class") else None),
                             confidence=n.get("confidence", 0.0),
                             status=NodeStatus(n["status"])) for n in g["nodes"]]
    graph.edges = [GraphEdge(source=e["source"], target=e["target"],
                             relationship=Relationship(e["relationship"]),
                             rationale=e["rationale"], why_pursue=e["why_pursue"],
                             confidence=e["confidence"], id=e["id"],
                             evidence_ids=e.get("evidence_ids", []),
                             conflict_flag=e.get("conflict_flag", False))
                   for e in g["edges"]]
    graph.evidence = [EvidenceCard(source_id=c["source_id"], summary=c["summary"],
                                   claim_type=ClaimType(c["claim_type"]), id=c["id"],
                                   supports=c.get("supports", ""),
                                   confidence=c.get("confidence", 0.0))
                      for c in g.get("evidence", [])]
    graph.sources = [ResearchSource(title=s["title"], id=s["id"], url=s.get("url"),
                                    origin=s.get("origin", "web"),
                                    quality_score=s.get("quality_score"),
                                    injection_flag=s.get("injection_flag", False))
                     for s in g.get("sources", [])]
    return graph


def restore_path(p: dict) -> SavedPath:
    return SavedPath(graph_id=p["graph_id"], node_sequence=p["node_sequence"],
                     id=p["id"], note=p.get("note"), created_at=p.get("created_at"))


def restore_export(e: dict) -> ExportArtifact:
    return ExportArtifact(artifact_type=ArtifactType(e["artifact_type"]),
                          path_ids=e["path_ids"], content=e["content"],
                          output_contract=e.get("output_contract", {}), id=e["id"],
                          fmt=e.get("fmt", "markdown"),
                          approved_by_user=e.get("approved_by_user", False),
                          created_at=e.get("created_at"))


def restore_project(p: dict) -> Project:
    return Project(owner_id=p.get("owner_id"), id=p["id"], title=p.get("title", ""),
                   train_opt_in=p.get("train_opt_in", False),
                   created_at=p.get("created_at"), deleted_at=p.get("deleted_at"))


def restore_comment(c: dict) -> Comment:
    return Comment(target_id=c["target_id"], body=c["body"], author=c.get("author", "user"),
                   id=c["id"], created_at=c.get("created_at"))
