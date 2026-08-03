"""PAIR orchestrator — sequences Prompt -> Analyze -> Iterate -> Refine.

Owns state transitions, the intent-approval gate (Art. I), provenance, and audit.
Retrieval is mediated by the SENTINEL broker on a no-secret research context (Art. XII).
"""
from __future__ import annotations
from .models import (PromptSession, AnchoredIntent, Graph, SavedPath, ExportArtifact,
                     ArtifactType, TrustTag, Project, Comment)
from .store import Store
from .engines import (IntentEngine, PossibilityEngine, DistinctnessNoveltyScorer,
                      GraphSynthesizer, ExportService, IMPLEMENTATION_READY)
from .providers import OfflineResearchProvider, LiveResearchProvider
from .engines import Candidate
from . import broker, config, synthesis

MIN_POSSIBILITIES = 8   # FR-012 / SC-002


class IntentNotApproved(Exception):
    ...


class NeedsClarification(Exception):       # FR-027: blocking questions before export
    def __init__(self, questions: list[str]):
        super().__init__("clarification_required")
        self.questions = questions


class NeedsApproval(Exception):            # Art. IV: implementation-ready needs human OK
    ...


def build_research_provider():
    """Live web research when configured, the seeded corpus otherwise.

    Offline stays the default so a fresh clone runs with no keys and no signup. Building
    the live provider is pure wiring — no network happens until a retrieval.
    """
    if config.provider_mode() != "live":
        return OfflineResearchProvider()
    from . import research_cache, search_backends
    params = {"max_results": 5, "wiki_results": 2}
    # Cached at the raw-payload seam, so safety.scan() and analysis.score_source() still
    # run on every retrieval — a cache hit must never inherit a stale trust verdict.
    return LiveResearchProvider(research_cache.wrap_search(
        search_backends.make_search_fn(**params), params=params))


def _as_candidate(d: "synthesis.Direction") -> Candidate:
    """Direction -> Candidate. Field-for-field; the two types stay separate only to keep
    engines.py free of any import of synthesis.py."""
    return Candidate(label=d.label, ring=d.ring, novelty_class=d.novelty_class,
                     rationale=d.rationale, why_pursue=d.why_pursue,
                     evidence_ids=list(d.evidence_ids), plausibility=d.plausibility)


class Orchestrator:
    def __init__(self, store: Store | None = None, research=None):
        self.store = store or Store()
        self.research = research if research is not None else build_research_provider()
        self.intent_engine = IntentEngine()
        self.possibility_engine = PossibilityEngine()
        self.scorer = DistinctnessNoveltyScorer()
        self.synth = GraphSynthesizer()
        self.exporter = ExportService()
        # Research session context: untrusted input, NO secrets (Art. XII).
        self.research_ctx = broker.SessionContext(
            has_untrusted_input=True, holds_secrets=False,
            egress_class="research_allowlist")
        self.contract = broker.AgentContract(
            allowed_jobs=["research a prompt", "build idea graph", "export research brief"],
            forbidden_actions=["send credentials out", "write outside workspace",
                               "reach cloud metadata"])

    # --- Projects (Phase 4) ---
    def create_project(self, title: str = "", train_opt_in: bool = False,
                       owner_id: str | None = None) -> Project:
        p = Project(title=title, train_opt_in=train_opt_in, owner_id=owner_id)
        self.store.add_project(p)
        self.store.audit.record(actor="user", user_action="project_created",
                                policy_verdict=f"train_opt_in={train_opt_in}")
        return p

    def delete_project(self, project_id: str) -> bool:
        ok = self.store.delete_project(project_id)
        self.store.audit.record(actor="user", user_action="project_deleted",
                                policy_verdict=f"ok={ok}")
        return ok

    def delete_export(self, export_id: str) -> bool:
        ok = self.store.delete_export(export_id)
        self.store.audit.record(actor="user", user_action="export_deleted",
                                policy_verdict=f"ok={ok}")
        return ok

    def add_comment(self, target_id: str, body: str, author: str = "user") -> Comment:
        c = Comment(target_id=target_id, body=body, author=author)
        self.store.add_comment(c)
        return c

    def comments_for(self, target_id: str) -> list[Comment]:
        return [c for c in self.store.comments.values() if c.target_id == target_id]

    def export_history(self, session_id: str) -> list[ExportArtifact]:
        # exports are keyed by path; trace via the session's current graph paths
        g = self.store.graph_for_session(session_id)
        gid = g.id if g else None
        out = []
        for e in self.store.exports.values():
            for pid in e.path_ids:
                p = self.store.paths.get(pid)
                if p and (gid is None or p.graph_id == gid or True):
                    out.append(e)
                    break
        return out

    # --- Prompt ---
    def create_session(self, prompt: str, project_id=None,
                        workspace_notes=None, owner_id: str | None = None) -> PromptSession:
        s = PromptSession(raw_prompt=prompt, project_id=project_id, owner_id=owner_id,
                          trust_tag=TrustTag.USER, workspace_notes=list(workspace_notes or []))
        self.store.add_session(s)
        self.store.audit.record(actor="user", user_action="prompt_intake",
                                policy_verdict="stored_verbatim")
        return s

    # --- Analyze ---
    def anchor(self, session_id: str, domain=None) -> AnchoredIntent:
        s = self.store.sessions[session_id]
        s.status = "anchoring"
        self.store.touch_session(s)
        ai = self.intent_engine.infer(session_id, s.raw_prompt, domain)
        self.store.add_intent(ai)
        s.status = "awaiting_intent_approval"
        self.store.touch_session(s)
        self.store.audit.record(actor="system", user_action="intent_anchored",
                                policy_verdict=f"confidence={ai.confidence}")
        return ai

    def approve_intent(self, session_id: str, summary=None, keywords=None,
                       approved: bool = True) -> AnchoredIntent:
        ai = self.store.intents[session_id]
        if summary is not None:
            ai.summary = summary; ai.edited_by_user = True
        if keywords is not None:
            if not (3 <= len(keywords) <= 7):
                raise ValueError("keywords must number 3..7 (FR-005)")
            ai.keywords = keywords; ai.edited_by_user = True
        ai.approved_by_user = approved
        self.store.touch_intent(ai)
        self.store.audit.record(actor="user", user_action="intent_approval",
                                policy_verdict=f"approved={approved}")
        return ai

    # --- Iterate ---
    def _build(self, session_id: str, ai: AnchoredIntent, *, parent_graph_id=None,
               include_workspace=False) -> Graph:
        s = self.store.sessions[session_id]
        # FR-034: research query is built from the anchored intent only — private
        # workspace notes are NOT included unless the user explicitly opts in.
        query = " ".join(ai.keywords)
        if include_workspace and s.workspace_notes:
            query += " " + " ".join(s.workspace_notes)
        req = broker.ToolCallRequest(tool="web.fetch", args={"q": query},
                                     intent="retrieve sources for anchored intent",
                                     data_sensitivity="public")
        verdict = broker.authorize(req, self.research_ctx, self.contract)
        self.store.audit.record(actor="system", user_action="retrieval",
                                tool_call_intent=req.intent,
                                contract_decision=verdict.contract_id,
                                policy_verdict=f"{verdict.severity}:{verdict.action}")
        sources, evidence = [], []
        if verdict.action == "ALLOW":
            sources = self.research.retrieve(query)
            evidence = self.research.evidence()
            flagged = [x.id for x in sources if x.injection_flag]
            if flagged:
                self.store.audit.record(
                    actor="system", user_action="research_content_excluded",
                    data_source_refs=flagged,
                    policy_verdict=f"injection_or_denied:{len(flagged)} excluded")
        # LLM synthesis first: the heuristic lenses produce the same ten templated labels
        # for every topic ("Invert the core assumption for X"), which is what makes the
        # offline mode read as a demo. propose_directions never raises and returns [] for
        # any failure, so a missing key, a rate limit or a malformed reply falls through
        # to those lenses rather than emptying the graph.
        raw = []
        if config.provider_mode() == "live":
            directions = synthesis.propose_directions(ai, evidence)
            raw = [_as_candidate(d) for d in directions]
            if directions:
                self.store.audit.record(
                    actor="system", user_action="llm_synthesis",
                    policy_verdict=f"directions={len(directions)}")
        candidates = self.scorer.score(raw or self.possibility_engine.generate(ai, evidence))
        g = self.synth.synthesize(session_id, ai, candidates, evidence, sources)
        g.parent_graph_id = parent_graph_id
        self.store.add_graph(g)
        self.store.set_current(session_id, g.id)
        self.store.audit.record(actor="system", user_action="graph_synthesized",
                                data_source_refs=[x.id for x in sources],
                                policy_verdict=f"nodes={g.node_count}")
        return g

    def expand(self, session_id: str) -> Graph:
        ai = self.store.intents[session_id]
        if not ai.approved_by_user:
            raise IntentNotApproved("intent_not_approved")   # Art. I gate (FR-007)
        s = self.store.sessions[session_id]
        s.status = "expanding"
        self.store.touch_session(s)
        g = self._build(session_id, ai)
        s.status = "ready"
        self.store.touch_session(s)
        return g

    # --- Phase 4: deeper exploration (FR-014 / FR-015) ---
    def pursue(self, session_id: str, node_id: str) -> Graph:
        """Promote a node to a new center and research its sub-possibilities."""
        g = self.store.graph_for_session(session_id)
        node = next((n for n in g.nodes if n.id == node_id), None)
        if not node:
            raise KeyError("node_not_found")
        self.store.push_history(session_id)                  # enable undo
        sub = self.intent_engine.infer(session_id, node.label)
        sub.approved_by_user = True                          # user already chose to pursue
        new_g = self._build(session_id, sub, parent_graph_id=g.id)
        self.store.audit.record(actor="user", user_action="pursue",
                                policy_verdict=f"from={node.label[:40]}")
        return new_g

    def prune(self, session_id: str, node_id: str) -> Graph:
        """Remove a node + its edge; provenance of the rest is preserved (FR-014)."""
        self.store.push_history(session_id)
        g = self.store.graph_for_session(session_id)
        g.nodes = [n for n in g.nodes if n.id != node_id]
        g.edges = [e for e in g.edges if e.target != node_id and e.source != node_id]
        g.version += 1
        self.store.touch_graph(g)
        self.store.audit.record(actor="user", user_action="prune",
                                policy_verdict=f"nodes={g.node_count}")
        return g

    def reanchor(self, session_id: str, graph_id: str) -> Graph:
        """Navigate back to a prior center; its graph is preserved intact (FR-014)."""
        g = self.store.graphs.get(graph_id)
        if not g or g.session_id != session_id:
            raise KeyError("graph_not_found")
        self.store.set_current(session_id, graph_id)
        self.store.audit.record(actor="user", user_action="reanchor",
                                policy_verdict=f"graph={graph_id[:8]}")
        return g

    def undo(self, session_id: str) -> Graph | None:
        """Restore the graph state prior to the last pursue/prune (FR-015)."""
        g = self.store.pop_history(session_id)
        self.store.audit.record(actor="user", user_action="undo",
                                policy_verdict="restored" if g else "nothing_to_undo")
        return g

    # --- steering / Refine ---
    def save_path(self, graph_id: str, node_sequence: list[str], note=None) -> SavedPath:
        p = SavedPath(graph_id=graph_id, node_sequence=node_sequence, note=note)
        self.store.add_path(p)
        return p

    def clarify_export(self, session_id: str, path_id: str) -> list[str]:
        ai = self.store.intents[session_id]
        g = self.store.graph_for_session(session_id)
        p = self.store.paths[path_id]
        return self.exporter.clarify(ai, g, p)

    def export(self, session_id: str, path_id: str,
               artifact_type: ArtifactType = ArtifactType.RESEARCH_BRIEF,
               approved: bool = False, acknowledge_clarifications: bool = False) -> ExportArtifact:
        ai = self.store.intents[session_id]
        g = self.store.graph_for_session(session_id)
        p = self.store.paths[path_id]
        # FR-027: ask blocking questions before producing the artifact.
        questions = self.exporter.clarify(ai, g, p)
        if questions and not acknowledge_clarifications:
            self.store.audit.record(actor="system", user_action="export_clarification_required",
                                    policy_verdict=f"{len(questions)} questions")
            raise NeedsClarification(questions)
        # Art. IV: implementation-ready artifacts require explicit human approval.
        if artifact_type in IMPLEMENTATION_READY and not approved:
            self.store.audit.record(actor="system", user_action="export_approval_required",
                                    policy_verdict=artifact_type.value)
            raise NeedsApproval()
        art = self.exporter.export(ai, g, p, artifact_type, approved=approved)
        self.store.add_export(art)
        self.store.audit.record(actor="user", user_action="export",
                                export_action=art.id,
                                policy_verdict=f"{artifact_type.value} approved={approved}")
        return art

    def compare(self, path_ids: list[str]) -> list[dict]:
        """Compare mode (T040): side-by-side summary of saved paths."""
        rows = []
        for pid in path_ids:
            p = self.store.paths.get(pid)
            if not p:
                continue
            g = self.store.graphs.get(p.graph_id)
            nodes = {n.id: n for n in g.nodes} if g else {}
            sel = [nodes[n] for n in p.node_sequence if n in nodes and nodes[n].type.value != "center"]
            sel_ids = {n.id for n in sel}
            ev = {eid for e in (g.edges if g else []) if e.target in sel_ids for eid in e.evidence_ids}
            # Phase 0 trust-strip: avg_confidence (fabricated scalar) and sourced (unearned
            # provenance claim) dropped; real provenance lands in Phase 1. Every non-center
            # node is presented as a hypothesis, so that count is the whole selection.
            rows.append({
                "path_id": pid,
                "labels": [n.label for n in sel],
                "hypothesis": len(sel),
                "evidence_count": len(ev),
            })
        return rows
