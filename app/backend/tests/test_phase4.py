"""Phase 4: persistence, projects, deeper exploration (T060-T065)."""
import pytest
from radicalgraph.orchestrator import Orchestrator
from radicalgraph.models import NodeType, NodeStatus
from radicalgraph import persistence

PROMPT = "How can AI agents improve cloud security with least-privilege identity and audit?"


@pytest.fixture
def orc():
    return Orchestrator()


def _ready(orc, prompt=PROMPT, workspace_notes=None):
    s = orc.create_session(prompt, workspace_notes=workspace_notes)
    orc.anchor(s.id); orc.approve_intent(s.id, approved=True)
    g = orc.expand(s.id)
    return s, g


# ---- FR-014 pursue ----
def test_pursue_creates_new_center_with_lineage(orc):
    s, g = _ready(orc)
    node = [n for n in g.nodes if n.type != NodeType.CENTER][0]
    g2 = orc.pursue(s.id, node.id)
    assert g2.id != g.id
    assert g2.parent_graph_id == g.id
    assert len([n for n in g2.nodes if n.type != NodeType.CENTER]) >= 8
    # current graph is now the pursued one
    assert orc.store.graph_for_session(s.id).id == g2.id


# ---- FR-014 prune + provenance preserved ----
def test_prune_removes_node_keeps_rest(orc):
    s, g = _ready(orc)
    poss = [n for n in g.nodes if n.type != NodeType.CENTER]
    victim = poss[0]
    before = len(g.nodes)
    g2 = orc.prune(s.id, victim.id)
    assert victim.id not in [n.id for n in g2.nodes]
    assert len(g2.nodes) == before - 1
    assert all(e.target != victim.id for e in g2.edges)
    assert g2.version == 2


# ---- FR-015 undo restores prior state ----
def test_undo_restores_pruned_node(orc):
    s, g = _ready(orc)
    poss = [n for n in g.nodes if n.type != NodeType.CENTER]
    victim = poss[0]
    n_before = len(g.nodes)
    orc.prune(s.id, victim.id)
    restored = orc.undo(s.id)
    assert restored is not None
    assert len(restored.nodes) == n_before
    assert victim.id in [n.id for n in restored.nodes]


# ---- FR-014 re-anchor back to a prior center ----
def test_reanchor_back_to_original(orc):
    s, g = _ready(orc)
    node = [n for n in g.nodes if n.type != NodeType.CENTER][0]
    orc.pursue(s.id, node.id)
    back = orc.reanchor(s.id, g.id)
    assert back.id == g.id
    assert orc.store.graph_for_session(s.id).id == g.id


# ---- FR-022 persistence: save & reopen ----
def test_snapshot_round_trip(orc):
    s, g = _ready(orc)
    paths = []
    blob = persistence.dumps(orc.store.intents[s.id], g, paths)
    intent2, g2, _ = persistence.loads(blob)
    assert intent2.keywords == orc.store.intents[s.id].keywords
    assert len(g2.nodes) == len(g.nodes)
    assert len(g2.edges) == len(g.edges)
    assert [n.label for n in g2.nodes] == [n.label for n in g.nodes]


# ---- FR-034 workspace/research separation ----
def test_workspace_notes_not_sent_to_research(orc):
    captured = {}

    class SpyProvider:
        def retrieve(self, query):
            captured["query"] = query
            return []
        def evidence(self):
            return []
    o = Orchestrator(research=SpyProvider())
    s = o.create_session(PROMPT, workspace_notes=["SECRET-CLIENT-NAME-ACME"])
    o.anchor(s.id); o.approve_intent(s.id, approved=True)
    o.expand(s.id)
    assert "SECRET-CLIENT-NAME-ACME" not in captured["query"]


# ---- FR-036 delete + no-train default ----
def test_project_default_no_train_and_delete_cascades(orc):
    p = orc.create_project("My exploration")
    assert p.train_opt_in is False                 # opt-out by default (Art. XI)
    s = orc.create_session(PROMPT, project_id=p.id)
    orc.anchor(s.id); orc.approve_intent(s.id, approved=True); orc.expand(s.id)
    assert orc.delete_project(p.id) is True
    assert s.id not in orc.store.sessions           # cascaded


# ---- T065 comments ----
def test_comments(orc):
    s, g = _ready(orc)
    node = [n for n in g.nodes if n.type != NodeType.CENTER][0]
    orc.add_comment(node.id, "needs a second source")
    cs = orc.comments_for(node.id)
    assert len(cs) == 1 and "second source" in cs[0].body


# ---- audit stays valid across all steering ----
def test_audit_valid_after_exploration(orc):
    s, g = _ready(orc)
    node = [n for n in g.nodes if n.type != NodeType.CENTER][0]
    orc.pursue(s.id, node.id)
    orc.undo(s.id)
    orc.prune(s.id, [n for n in orc.store.graph_for_session(s.id).nodes
                     if n.type != NodeType.CENTER][0].id)
    assert orc.store.audit.verify_chain() is True
