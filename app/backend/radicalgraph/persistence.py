"""Project persistence — Phase 4 (FR-022/FR-017 save & reopen).

Serializes a session's reopen-able unit (anchored intent + current graph + saved paths)
to a JSON-able dict, and reconstructs it via codecs.py. This remains the format for the
user-facing "download project" snapshot; the restore logic itself now lives in codecs.py
(shared with db.py's Postgres hydration) instead of being duplicated here.
"""
from __future__ import annotations
import json
from .models import AnchoredIntent, Graph, SavedPath, to_dict
from . import codecs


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
    intent = codecs.restore_intent(snap["intent"])
    graph = codecs.restore_graph(snap["graph"])
    paths = [codecs.restore_path(p) for p in snap.get("paths", [])]
    return intent, graph, paths
