"""Postgres-backed Store: write-through + hydration round-trip.

Requires sqlalchemy (not part of the zero-dependency core — see requirements.txt). Uses a
throwaway sqlite file as a stand-in for Postgres to exercise db.py's generic table/upsert/
load path without needing a real Postgres server; sqlite and Postgres share the non-PG
branch of db.upsert's dialect check, so this covers the emulated-upsert code path (the
`ON CONFLICT` Postgres branch is exercised structurally but not against a real server —
that needs a real Cloud SQL instance / local Postgres, out of scope for this sandbox).
"""
import importlib.util
import os
import tempfile

import pytest

if importlib.util.find_spec("sqlalchemy") is None:
    pytest.skip("sqlalchemy not installed", allow_module_level=True)

from radicalgraph.orchestrator import Orchestrator
from radicalgraph.models import NodeType


PROMPT = "How can AI agents improve cloud security with least-privilege identity?"


@pytest.fixture
def db_url(monkeypatch):
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    os.remove(path)  # let sqlite create it fresh
    url = f"sqlite:///{path}"
    monkeypatch.setenv("DATABASE_URL", url)
    # db.py caches its engine/table at module scope; reset between tests.
    import radicalgraph.db as db
    db._ENGINE = None
    db._METADATA = None
    db._TABLE = None
    yield url
    if os.path.exists(path):
        os.remove(path)


def test_session_survives_process_restart(db_url):
    orc = Orchestrator()
    s = orc.create_session(PROMPT, owner_id="user-1")
    orc.anchor(s.id)
    orc.approve_intent(s.id, approved=True)
    g = orc.expand(s.id)

    # Simulate a redeploy: a brand new Orchestrator/Store, same DATABASE_URL.
    orc2 = Orchestrator()
    assert s.id in orc2.store.sessions
    assert orc2.store.sessions[s.id].owner_id == "user-1"
    assert orc2.store.intents[s.id].approved_by_user is True
    restored_graph = orc2.store.graph_for_session(s.id)
    assert restored_graph is not None
    assert len(restored_graph.nodes) == len(g.nodes)


def test_project_delete_cascades_in_db(db_url):
    orc = Orchestrator()
    p = orc.create_project("My exploration", owner_id="user-1")
    s = orc.create_session(PROMPT, project_id=p.id, owner_id="user-1")
    orc.anchor(s.id)
    orc.approve_intent(s.id, approved=True)
    orc.expand(s.id)
    assert orc.delete_project(p.id) is True

    orc2 = Orchestrator()
    assert s.id not in orc2.store.sessions
    # tombstoned, not resurrected
    assert orc2.store.projects[p.id].deleted_at is not None


def test_prune_mutation_persists(db_url):
    orc = Orchestrator()
    s = orc.create_session(PROMPT, owner_id="user-1")
    orc.anchor(s.id)
    orc.approve_intent(s.id, approved=True)
    g = orc.expand(s.id)
    victim = [n for n in g.nodes if n.type != NodeType.CENTER][0]
    orc.prune(s.id, victim.id)

    orc2 = Orchestrator()
    g2 = orc2.store.graph_for_session(s.id)
    assert victim.id not in [n.id for n in g2.nodes]
    assert g2.version == 2
