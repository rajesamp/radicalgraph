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
    art = orc.export(s.id, p.id, ArtifactType.FEATURE_SPEC, approved=True)
    for section in ("# Feature Specification", "## Problem statement", "## Goals",
                    "## Non-goals", "## User stories", "## Requirements",
                    "## Success metrics", "## Open questions"):
        assert section in art.content


# US4.2 — missing/weak basis triggers clarifying questions before export
def test_clarify_before_export_on_all_hypothesis(orc):
    s, g = _ready_graph(orc)
    p = _path(orc, g, NodeStatus.HYPOTHESIS)
    with pytest.raises(NeedsClarification) as ei:
        orc.export(s.id, p.id, ArtifactType.RESEARCH_BRIEF)
    assert ei.value.questions
    # acknowledging proceeds
    art = orc.export(s.id, p.id, ArtifactType.RESEARCH_BRIEF, acknowledge_clarifications=True)
    assert art.content


# US4 / Art. IV — implementation-ready artifact requires approval
def test_impl_ready_requires_approval(orc):
    s, g = _ready_graph(orc)
    p = _path(orc, g, NodeStatus.SOURCED)
    with pytest.raises(NeedsApproval):
        orc.export(s.id, p.id, ArtifactType.FEATURE_SPEC, approved=False)
    art = orc.export(s.id, p.id, ArtifactType.FEATURE_SPEC, approved=True)
    assert art.approved_by_user is True


# research_brief is NOT implementation-ready -> no approval needed (sourced path, no clarify)
def test_brief_no_approval_needed(orc):
    s, g = _ready_graph(orc)
    p = _path(orc, g, NodeStatus.SOURCED)
    art = orc.export(s.id, p.id, ArtifactType.RESEARCH_BRIEF)
    assert art.content and art.approved_by_user is False


# US4.4 — same path, multiple artifact types
def test_same_path_multiple_artifacts(orc):
    s, g = _ready_graph(orc)
    p = _path(orc, g, NodeStatus.SOURCED)
    a = orc.export(s.id, p.id, ArtifactType.READING_LIST)
    b = orc.export(s.id, p.id, ArtifactType.EXPERIMENT_PLAN)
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


# T040 — compare mode
def test_compare_paths(orc):
    s, g = _ready_graph(orc)
    p1 = _path(orc, g, NodeStatus.SOURCED)
    p2 = _path(orc, g, NodeStatus.HYPOTHESIS)
    rows = orc.compare([p1.id, p2.id])
    assert len(rows) == 2
    assert all("avg_confidence" in r and "labels" in r for r in rows)
