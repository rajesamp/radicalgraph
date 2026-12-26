"""Project persistence — Phase 4 (FR-022/FR-017 save & reopen).

Serializes a session's reopen-able unit (anchored intent + current graph + saved paths)
to a JSON-able dict, and reconstructs it. In production this writes to the primary DB /
object storage; here it's a portable JSON snapshot so a graph survives a restart.
"""
from __future__ import annotations
import json
from .models import (AnchoredIntent, Graph, GraphNode, GraphEdge, EvidenceCard,
                     ResearchSource, SavedPath, NodeType, NodeStatus, NoveltyClass,
                     Relationship, ClaimType, to_dict)


def snapshot(intent: AnchoredIntent, graph: Graph, paths: list[SavedPath]) -> dict:
    return {
        "version": 1,
        "intent": to_dict(intent),
        "graph": to_dict(graph),
        "paths": [to_dict(p) for p in paths],
    }


def dumps(intent, graph, paths) -> str:
    return json.dumps(snapshot(intent, graph, paths), indent=2)


def loads(blob: str) -> tuple[AnchoredIntent, Graph, list[SavedPath]]:
    return restore(json.loads(blob))


def restore(snap: dict) -> tuple[AnchoredIntent, Graph, list[SavedPath]]:
    i = snap["intent"]
    intent = AnchoredIntent(
        session_id=i["session_id"], summary=i["summary"], keywords=i["keywords"],
        id=i["id"], assumptions=i.get("assumptions", []),
        ambiguities=i.get("ambiguities", []), confidence=i.get("confidence", 0.0),
        clarifying_question=i.get("clarifying_question"),
        approved_by_user=i.get("approved_by_user", False),
        edited_by_user=i.get("edited_by_user", False))
    g = snap["graph"]
    graph = Graph(session_id=g["session_id"], id=g["id"], version=g.get("version", 1),
                  parent_graph_id=g.get("parent_graph_id"))
    graph.nodes = [GraphNode(label=n["label"], type=NodeType(n["type"]), ring=n["ring"],
                             id=n["id"], novelty_class=(NoveltyClass(n["novelty_class"])
                             if n.get("novelty_class") else None),
                             confidence=n.get("confidence", 0.0),
                             priority=n.get("priority", 0), status=NodeStatus(n["status"])) for n in g["nodes"]]
    graph.edges = [GraphEdge(source=e["source"], target=e["target"],
                             relationship=Relationship(e["relationship"]),
                             rationale=e["rationale"], why_pursue=e["why_pursue"],
                             confidence=e["confidence"], id=e["id"],
                             evidence_ids=e.get("evidence_ids", []),
                             prediction=e.get("prediction", ""), conflict_flag=e.get("conflict_flag", False))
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
    paths = [SavedPath(graph_id=p["graph_id"], node_sequence=p["node_sequence"],
                       id=p["id"], note=p.get("note")) for p in snap.get("paths", [])]
    return intent, graph, paths
