"""Phase 6 — validation against success criteria (tasks T080–T085).

Machine-checkable here: SC-001 (T080), SC-002 (T081), SC-003 (T082), SC-005 (T084),
plus the T076 append-only audit sink. SC-004 (unaided user < 3 min path→brief) and SC-006
(≥70% of users find a direction) require human studies and are validated manually —
see tasks.md Phase 6 notes.
"""
import os
import tempfile
import time

import pytest
from radicalgraph.audit import AuditLog, ChainedAuditLog
from radicalgraph.orchestrator import Orchestrator
from radicalgraph.models import NodeStatus, NodeType

PROMPT = "How can AI agents improve cloud security with least-privilege identity and audit?"

GENERIC_LABELS = {"overview", "introduction", "misc", "other", "general", "ideas"}


@pytest.fixture
def orc():
    return Orchestrator()


def _expanded(orc):
    s = orc.create_session(PROMPT)
    orc.anchor(s.id)
    orc.approve_intent(s.id, approved=True)
    return s, orc.expand(s.id)


# ---- T080 / SC-001: anchored intent presented in < 15s ----
def test_sc001_intent_latency_under_15s(orc):
    s = orc.create_session(PROMPT)
    t0 = time.monotonic()
    ai = orc.anchor(s.id)
    elapsed = time.monotonic() - t0
    assert ai.summary
    assert elapsed < 15.0, f"intent took {elapsed:.2f}s (SC-001 budget 15s)"


# ---- T081 / SC-002: ≥8 meaningfully distinct, non-generic possibilities ----
def test_sc002_at_least_8_distinct_non_generic(orc):
    _, g = _expanded(orc)
    labels = [n.label for n in g.nodes if n.type != NodeType.CENTER]
    assert len(labels) >= 8
    assert len({l.lower().strip() for l in labels}) == len(labels)  # no duplicates
    for l in labels:
        assert l.lower().strip() not in GENERIC_LABELS, f"generic label: {l!r}"
        assert len(l.split()) >= 2, f"label too thin to be meaningful: {l!r}"


# ---- T082 / SC-003: 100% of edges carry reason + confidence + evidence-or-label ----
def test_sc003_all_edges_fully_annotated(orc):
    _, g = _expanded(orc)
    nodes = {n.id: n for n in g.nodes}
    assert g.edges
    for e in g.edges:
        assert e.rationale and e.why_pursue, f"edge {e.source}->{e.target} missing reason"
        assert e.confidence is not None and 0.0 <= e.confidence <= 1.0
        assert e.evidence_ids or nodes[e.target].status == NodeStatus.HYPOTHESIS


# ---- T084 / SC-005: zero unsourced claims presented as fact ----
def test_sc005_no_unsourced_claim_presented_as_fact(orc):
    _, g = _expanded(orc)
    sourced_targets = {e.target for e in g.edges if e.evidence_ids}
    for n in g.nodes:
        if n.type == NodeType.CENTER:
            continue
        if n.id not in sourced_targets:
            assert n.status == NodeStatus.HYPOTHESIS, \
                f"unsourced node {n.label!r} not labeled hypothesis"
    # every cited evidence id must resolve to a real card (audit trail intact)
    cards = {c.id for c in g.evidence}
    for e in g.edges:
        for eid in e.evidence_ids:
            assert eid in cards, f"dangling evidence ref {eid}"


# ---- T076 / Art. X: append-only sink persists the chain and detects tamper ----
def test_chained_audit_log_persists_and_detects_tamper():
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "audit.jsonl")
        log = AuditLog(sink=ChainedAuditLog(path, retention_days=365))
        log.record(actor="user", user_action="prompt_intake")
        log.record(actor="system", user_action="intent_anchored")
        assert os.path.exists(path)
        assert os.path.exists(path + ".manifest.json")
        assert log.verify_sink() is True
        assert len(log._sink.load_entries()) == 2
        # out-of-band edit of the persisted file must be detected on replay
        lines = open(path).read().splitlines()
        lines[0] = lines[0].replace("prompt_intake", "tampered")
        with open(path, "w") as f:
            f.write("\n".join(lines) + "\n")
        assert log.verify_sink() is False
