"""Ranking behavior with deterministic, synthetic prompts and local data only."""
from radicalgraph import persistence, predictions
from radicalgraph.models import ClaimType, EvidenceCard, ResearchSource, NodeStatus
from radicalgraph.orchestrator import Orchestrator


def expand(prompt, research=None, keywords=None):
    app = Orchestrator(research=research)
    sid = app.create_session(prompt).id
    app.anchor(sid)
    app.approve_intent(sid, keywords=keywords)
    return app, app.expand(sid)


def test_context_changes_lead_and_keeps_explanations_aligned():
    for prompt, lead in [
        ("Cloud security for agents with sensitive tools and approval actions", "Gate sensitive actions"),
        ("Cloud security for agents with audit logs and tamper detection", "Verify audit records"),
        ("Reduce prompt injection in RAG pipelines", "Isolate retrieved text"),
        ("Plan a community garden workshop", "Send a reminder"),
    ]:
        _, graph = expand(prompt)
        assert graph.nodes[1].label == lead
        scores = [n.priority for n in graph.nodes[1:]]
        assert scores == sorted(scores, reverse=True)
        assert len(graph.edges) == len(scores)
        for node, edge in zip(graph.nodes[1:], graph.edges):
            assert edge.target == node.id
            assert edge.prediction and edge.why_pursue and edge.rationale
            assert "%" not in edge.prediction


def test_equal_matches_use_only_related_evidence():
    _, graph = expand("Audit cloud security")
    assert graph.nodes[1].label == "Verify audit records"
    assert graph.nodes[1].priority > graph.nodes[2].priority
    assert len(graph.evidence) == 1 and graph.sources[0].origin == "seeded"
    assert graph.edges[0].evidence_ids == [graph.evidence[0].id]
    assert all(not edge.evidence_ids for edge in graph.edges[1:])


def test_no_substring_evidence_and_no_invented_winner():
    _, graph = expand("Auditorium seating arrangements")
    assert not graph.evidence
    assert all(n.priority == 0 and n.status == NodeStatus.HYPOTHESIS
               for n in graph.nodes[1:])
    _, graph = expand("Cloud security approval")
    assert graph.nodes[1].priority == graph.nodes[2].priority > 0


def test_approved_keywords_replace_original_context():
    _, graph = expand("Audit log security", keywords=["RAG", "prompt", "injection"])
    assert graph.nodes[1].label == "Isolate retrieved text"
    assert [e.supports for e in graph.evidence] == ["injection"]


def test_conflicts_and_low_quality_cannot_lead():
    class Synthetic:
        def retrieve(self, query):
            return [ResearchSource(title="Synthetic", id="demo", quality_score=self.quality)]

        def evidence(self):
            return [EvidenceCard(source_id="demo", supports="audit", summary=text,
                                 claim_type=ClaimType.INTERPRETATION) for text in self.texts]

    for quality, texts in [(0.2, ["test"]), (0.9, ["increases risk", "reduces risk"])]:
        provider = Synthetic()
        provider.quality, provider.texts = quality, texts
        _, graph = expand("Cloud audit logs security", provider)
        assert graph.nodes[-1].label == "Verify audit records"
        assert graph.nodes[-1].status == NodeStatus.NEEDS_REVIEW
        assert graph.nodes[-1].priority < 0
        assert graph.edges[-1].conflict_flag == (len(texts) > 1)


def test_follow_up_undo_snapshot_and_export():
    app, graph = expand("Audit logs cloud security with identity")
    sid = graph.session_id
    child = app.pursue(sid, graph.nodes[1].id)
    assert child.nodes[0].label == graph.nodes[1].label
    assert child.nodes[1].label == "Reduce alert noise"
    assert "Related check" in child.edges[0].rationale
    assert app.undo(sid).id == graph.id
    path = app.save_path(graph.id, [graph.nodes[0].id, graph.nodes[1].id])
    intent = app.store.intents[sid]
    _, copy, _ = persistence.loads(persistence.dumps(intent, graph, [path]))
    assert copy.nodes == graph.nodes and copy.edges == graph.edges
    brief = app.export(sid, path.id)
    assert graph.edges[0].prediction in brief.content
    assert "not probabilities" in brief.content
    assert len(brief.output_contract["evidence_summary"]) == 1


def test_followups_resolve_inside_domain():
    for rules in (predictions.SECURITY, predictions.GENERAL):
        titles = {r.title for r in rules}
        assert len(titles) == len(rules)
        assert all(r.follow_up in titles - {r.title} for r in rules)
