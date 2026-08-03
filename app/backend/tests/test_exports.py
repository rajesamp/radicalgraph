"""US4 (Phase 2): spec export & review gates. Pure-Python."""
import pytest
from radicalgraph.orchestrator import (Orchestrator, NeedsClarification, NeedsApproval)
from radicalgraph.models import NodeType, NodeStatus, ArtifactType

PROMPT = "How can AI agents improve cloud security with least-privilege identity and audit?"


def _ready_graph(orc):
    s = orc.create_session(PROMPT)
    orc.anchor(s.id); orc.approve_intent(s.id, approved=True)
    g = orc.expand(s.id)
    return s, g


def _path(orc, g, status=None):
    center = [n for n in g.nodes if n.type == NodeType.CENTER][0]
    poss = [n for n in g.nodes if n.type != NodeType.CENTER]
    if status:
        poss = [n for n in poss if n.status == status] or poss
    return orc.save_path(g.id, [center.id, poss[0].id])


@pytest.fixture
def orc():
    return Orchestrator()


# US4.1 — feature spec has the required sections
def test_feature_spec_sections(orc):
    s, g = _ready_graph(orc)
    p = _path(orc, g, NodeStatus.SOURCED)
    # acknowledge_clarifications is now required on every export (see
    # test_brief_no_approval_needed); this test is about sections, not about the gate.
    art = orc.export(s.id, p.id, ArtifactType.FEATURE_SPEC, approved=True,
                     acknowledge_clarifications=True)
    for section in ("# Feature Specification", "## Problem statement", "## Goals",
                    "## Non-goals", "## User stories", "## Requirements",
                    "## Success metrics", "## Open questions"):
        assert section in art.content


# US4.2 — clarifying questions block an export until they are acknowledged. Phase 0 made
# the questions unconditional, so this test no longer proves the all-hypothesis path is
# what TRIGGERS them (test_honesty::test_clarify_is_identical_for_sourced_and_hypothesis_
# paths owns that now); what it still owns, and nothing else does, is the acknowledge
# handshake — raise, then acknowledge, then the artifact is produced.
def test_clarify_before_export_on_all_hypothesis(orc):
    s, g = _ready_graph(orc)
    p = _path(orc, g, NodeStatus.HYPOTHESIS)
    with pytest.raises(NeedsClarification) as ei:
        orc.export(s.id, p.id, ArtifactType.RESEARCH_BRIEF)
    assert ei.value.questions
    # acknowledging proceeds
    art = orc.export(s.id, p.id, ArtifactType.RESEARCH_BRIEF, acknowledge_clarifications=True)
    assert art.content


# US4 / Art. IV — implementation-ready artifact requires approval. The clarification is
# acknowledged on BOTH calls so the only variable left is `approved`; without that, the
# unconditional clarification would fire first and NeedsApproval would never be reached.
def test_impl_ready_requires_approval(orc):
    s, g = _ready_graph(orc)
    p = _path(orc, g, NodeStatus.SOURCED)
    with pytest.raises(NeedsApproval):
        orc.export(s.id, p.id, ArtifactType.FEATURE_SPEC, approved=False,
                   acknowledge_clarifications=True)
    art = orc.export(s.id, p.id, ArtifactType.FEATURE_SPEC, approved=True,
                     acknowledge_clarifications=True)
    assert art.approved_by_user is True


# research_brief is NOT implementation-ready -> no Art. IV approval needed.
#
# Until Phase 0 this test exported a SOURCED path with NO acknowledge_clarifications and
# expected success — i.e. it encoded the pre-Phase-0 behaviour in which clarify() fired
# only for a weak basis, so reaching an artifact without the dialog *meant* "this path is
# validated". That absence was itself a sourcedness oracle, and ST-0.2.2 removed it: the
# questions are now unconditional. The first half below pins that new contract on a
# SOURCED path (test_clarify_before_export_on_all_hypothesis pins the handshake on a
# HYPOTHESIS one; test_honesty owns the same-questions-either-way comparison).
#
# The second half is what this test was really for and still is the only place asserting
# it: once the clarification is out of the way, research_brief needs no approval — the
# exact inverse of test_impl_ready_requires_approval on the same path and same graph.
def test_brief_no_approval_needed(orc):
    s, g = _ready_graph(orc)
    p = _path(orc, g, NodeStatus.SOURCED)
    with pytest.raises(NeedsClarification) as ei:
        orc.export(s.id, p.id, ArtifactType.RESEARCH_BRIEF)
    assert ei.value.questions
    art = orc.export(s.id, p.id, ArtifactType.RESEARCH_BRIEF,
                     acknowledge_clarifications=True)
    assert art.content and art.approved_by_user is False


# US4.4 — same path, multiple artifact types
def test_same_path_multiple_artifacts(orc):
    s, g = _ready_graph(orc)
    p = _path(orc, g, NodeStatus.SOURCED)
    a = orc.export(s.id, p.id, ArtifactType.READING_LIST, acknowledge_clarifications=True)
    b = orc.export(s.id, p.id, ArtifactType.EXPERIMENT_PLAN, acknowledge_clarifications=True)
    assert a.artifact_type != b.artifact_type
    assert "# Reading List" in a.content and "# Experiment Plan" in b.content


# US4.3 — every export carries the full output contract w/ sources + confidence
def test_output_contract_keys_on_every_type(orc):
    s, g = _ready_graph(orc)
    p = _path(orc, g, NodeStatus.SOURCED)
    for at in ArtifactType:
        approved = at.value in ("feature_spec", "product_epic", "implementation_backlog")
        art = orc.export(s.id, p.id, at, approved=approved, acknowledge_clarifications=True)
        for key in ("original_prompt", "anchored_intent", "selected_path",
                    "evidence_summary", "open_questions", "risks_unknowns",
                    "recommended_next_step", "source_urls", "confidence_labels"):
            assert key in art.output_contract


# T040 — compare mode. Asserted "avg_confidence" until Phase 0: that field was a
# fabricated scalar and "sourced" an unearned provenance claim, both stripped (ST-0.2.1).
def test_compare_paths(orc):
    s, g = _ready_graph(orc)
    p1 = _path(orc, g, NodeStatus.SOURCED)
    p2 = _path(orc, g, NodeStatus.HYPOTHESIS)
    rows = orc.compare([p1.id, p2.id])
    assert len(rows) == 2
    assert all("labels" in r and "evidence_count" in r and "hypothesis" in r for r in rows)
    assert not any("avg_confidence" in r or "sourced" in r for r in rows)
