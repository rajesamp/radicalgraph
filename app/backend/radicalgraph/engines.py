"""PAIR pipeline engines — implements contracts/pipeline-services.md.

Heuristic, deterministic, offline. Each engine enforces its spec invariants:
- IntentEngine: 3..7 keywords; clarifying question on thin prompts (FR-004/5/6).
- PossibilityEngine: >=8 distinct, non-obvious candidates (FR-010/12).
- Scorer: distinctness gate (Q8: cosine>=0.25 ~ Jaccard distance>=0.25); blended
  confidence (Q7) (FR-011/16).
- GraphSynthesizer: every edge has rationale+why_pursue+confidence + (evidence OR
  hypothesis target). Hard invariant (Art. II / FR-014 / SC-003).
- ExportService (Phase 2): research brief + feature spec / epic / experiment plan /
  reading list / implementation backlog; required output_contract on every export
  (FR-026); pre-export clarifying questions (FR-027).
"""
from __future__ import annotations
from dataclasses import dataclass
from .models import (AnchoredIntent, EvidenceCard, ResearchSource, Graph, GraphNode,
                     GraphEdge, NodeType, NodeStatus, NoveltyClass, Relationship,
                     ArtifactType, ExportArtifact, SavedPath)
from . import analysis

LOW_QUALITY = 0.4   # below this, a sourced direction is flagged needs_review (FR-016)

_STOP = set("the a an of to for and or in on with my our your make better more how why "
            "what ways way improve increase reduce help me i we us into around about be is "
            "are can do does should could would will it this that these those as at by".split())

DISTINCT_MIN = 0.25   # clarify Q8 threshold (distance)

# Phase 0 position: every direction is an unvalidated hypothesis, so why_pursue says that
# unconditionally. synthesis.py carries the same literal as WHY_PURSUE_FALLBACK — it
# deliberately does not import this module (see synthesis.Direction); change both together.
WHY_PURSUE = "Unvalidated hypothesis — validate against primary sources before relying on it."

# Phase 0 fixture guard. providers.py seeds a demo corpus under example.org and
# analysis.py scores that host 0.85; presenting those URLs as citations fabricates
# provenance. Substitution only, applied on every egress path out of this module — the
# rendered markdown AND output_contract["source_urls"], because api.py returns the
# contract verbatim in the POST /exports body. Rewriting a string is not a provenance
# guarantee; the corpus and the trust table are Phase 1's to fix, at which point this
# helper and its four call sites can be deleted together.
_FIXTURE_HOST = "example.org"
FIXTURE_SOURCE_TEXT = "seeded demo fixture — not a real source"

# Artifact types that drive code/work and therefore require human approval (Art. IV).
IMPLEMENTATION_READY = {ArtifactType.FEATURE_SPEC, ArtifactType.PRODUCT_EPIC,
                        ArtifactType.IMPLEMENTATION_BACKLOG}


# ---------------- IntentEngine ----------------
class IntentEngine:
    LOW_CONF = 0.45

    def infer(self, session_id: str, prompt: str, domain: str | None = None) -> AnchoredIntent:
        words = [w for w in _clean(prompt).split() if len(w) > 2 and w not in _STOP]
        seen: list[str] = []
        for w in words:
            if w not in seen:
                seen.append(w)
        keywords = seen[:5]
        confidence = min(0.95, 0.4 + 0.12 * len(keywords))
        clarifying = None
        if len(keywords) < 3:
            clarifying = ("Your prompt is broad — what outcome are you after, and in which "
                          "domain (e.g. AI security, cloud, product)?")
            keywords = (keywords + ["intent", "scope", "goal"])[:3]
            confidence = min(confidence, self.LOW_CONF)
        summary = (f"Explore \"{prompt.strip()}\" by anchoring on its core: "
                   f"{', '.join(keywords)}.")
        ai = AnchoredIntent(session_id=session_id, summary=summary, keywords=keywords,
                            assumptions=["User wants exploration, not a single answer."],
                            ambiguities=([clarifying] if clarifying else []),
                            confidence=round(confidence, 2),
                            clarifying_question=clarifying)
        assert 3 <= len(ai.keywords) <= 7, "FR-005 keyword bound violated"
        return ai


# ---------------- PossibilityEngine ----------------
@dataclass
class Candidate:
    label: str
    ring: int
    novelty_class: NoveltyClass
    rationale: str
    why_pursue: str
    evidence_ids: list[str]
    plausibility: float


_LENSES = [
    ("Invert the core assumption", NoveltyClass.CONTRARIAN, 2, 0.6, None),
    ("Borrow from biology / swarms", NoveltyClass.SURPRISING, 2, 0.55, None),
    ("Remove the hardest constraint", NoveltyClass.SURPRISING, 2, 0.6, None),
    ("Steal a mechanic from an adjacent industry", NoveltyClass.ADJACENT, 1, 0.7, None),
    ("Project ten years forward", NoveltyClass.SPECULATIVE, 2, 0.5, None),
    ("Turn the scarce resource into a market", NoveltyClass.SURPRISING, 2, 0.55, None),
    ("Least-privilege identity first", NoveltyClass.ADJACENT, 1, 0.75, "least-privilege"),
    ("Default-deny egress + metadata isolation", NoveltyClass.ADJACENT, 1, 0.78, "egress"),
    ("Tamper-evident audit by design", NoveltyClass.ADJACENT, 1, 0.72, "audit"),
    ("Treat retrieved content as untrusted", NoveltyClass.ADJACENT, 1, 0.8, "injection"),
]


class PossibilityEngine:
    def generate(self, intent: AnchoredIntent, evidence: list[EvidenceCard]) -> list[Candidate]:
        topic = " ".join(intent.keywords[:2]) or "the problem"
        ev_by_key: dict[str, list[str]] = {}
        for e in evidence:
            ev_by_key.setdefault(e.supports, []).append(e.id)
        cands: list[Candidate] = []
        for label, novelty, ring, plaus, key in _LENSES:
            eids = ev_by_key.get(key, []) if key else []
            cands.append(Candidate(
                label=f"{label} for {topic}",
                ring=ring, novelty_class=novelty,
                rationale=f"Apply the lens '{label.lower()}' to {topic} to surface a "
                          f"direction not implied by the prompt.",
                # Phase 0: one string for every candidate. Branching on `eids` here (the
                # same predicate that sets NodeStatus.SOURCED) let a reader recover the
                # status split from rendered prose, which is what the marker fix removed.
                why_pursue=WHY_PURSUE,
                evidence_ids=eids, plausibility=plaus))
        return cands


# ---------------- DistinctnessNoveltyScorer ----------------
class DistinctnessNoveltyScorer:
    def score(self, candidates: list[Candidate]) -> list[Candidate]:
        kept: list[Candidate] = []
        for c in candidates:
            if all(_distance(c.label, k.label) >= DISTINCT_MIN for k in kept):
                kept.append(c)
        return kept

    @staticmethod
    def confidence(c: Candidate, evidence: list[EvidenceCard]) -> float:
        ev = [e for e in evidence if e.id in c.evidence_ids]
        source_quality = max((e.confidence for e in ev), default=0.0)
        corroboration = min(1.0, len(ev) / 2.0)
        return round(0.5 * source_quality + 0.3 * corroboration + 0.2 * c.plausibility, 2)


# ---------------- GraphSynthesizer ----------------
class GraphSynthesizer:
    def synthesize(self, session_id: str, intent: AnchoredIntent,
                   candidates: list[Candidate], evidence: list[EvidenceCard],
                   sources: list[ResearchSource] | None = None) -> Graph:
        g = Graph(session_id=session_id)
        g.evidence = list(evidence)
        g.sources = list(sources or [])
        center = GraphNode(label=" / ".join(intent.keywords), type=NodeType.CENTER,
                           ring=0, confidence=intent.confidence, status=NodeStatus.SOURCED)
        g.nodes.append(center)
        scorer = DistinctnessNoveltyScorer()
        # Phase 3: contradiction detection (FR-017) + source-quality lookup (FR-016).
        conflict_ids = {i for pair in analysis.detect_conflicts(evidence) for i in pair}
        src_quality = {s.id: (s.quality_score or 0.0) for s in g.sources}
        ev_by_id = {e.id: e for e in evidence}
        for c in candidates:
            conf = scorer.confidence(c, evidence)
            sourced = bool(c.evidence_ids)
            in_conflict = any(eid in conflict_ids for eid in c.evidence_ids)
            # "Is anything credible behind this?" — so the BEST source decides, not the
            # weakest. Under the heuristic lenses each candidate cited at most one card,
            # where min and max agree; once synthesis cites several, min() meant a single
            # weak corroborating link could bury a direction that NIST also supports, and
            # nearly every node came back needs_review.
            low_quality = sourced and max(
                (src_quality.get(ev_by_id[eid].source_id, 0.0)
                 for eid in c.evidence_ids if eid in ev_by_id), default=0.0) < LOW_QUALITY
            if not sourced:
                status = NodeStatus.HYPOTHESIS
            elif in_conflict or low_quality:
                status = NodeStatus.NEEDS_REVIEW       # FR-016 human-review state
            else:
                status = NodeStatus.SOURCED
            node = GraphNode(
                label=c.label, ring=c.ring, novelty_class=c.novelty_class,
                confidence=conf,
                type=(NodeType.HYPOTHESIS if not sourced else
                      NodeType.ADJACENT if c.ring == 1 else NodeType.UNKNOWN),
                status=status)
            g.nodes.append(node)
            edge = GraphEdge(
                source=center.id, target=node.id, relationship=Relationship.EXPANDS,
                rationale=c.rationale, why_pursue=c.why_pursue, confidence=conf,
                evidence_ids=c.evidence_ids, conflict_flag=in_conflict)
            assert edge.rationale and edge.why_pursue and edge.confidence is not None
            assert edge.evidence_ids or node.status == NodeStatus.HYPOTHESIS, \
                "Edge has no evidence and target is not a hypothesis (Art. II)"
            g.edges.append(edge)
        return g


# ---------------- ExportService (Phase 2) ----------------
@dataclass
class _Selected:
    node: GraphNode
    edge: GraphEdge | None
    evidence: list[EvidenceCard]
    urls: list[str]


class ExportService:
    # Raised on EVERY export that selects anything (FR-027). It is deliberately NOT gated
    # on NodeStatus: a status-gated question is a sourcedness oracle, because a client can
    # enumerate which directions are validated by POSTing /exports without
    # acknowledge_clarifications and reading 201 vs 409. The dialog's ABSENCE would say
    # "this one is validated" — the display layer presenting a direction as sourced by
    # omission, which is what ST-0.2.2 forbids.
    # The low-quality / conflicting-evidence caveat (FR-016) is folded in rather than asked
    # separately, for the same reason: NEEDS_REVIEW is only reachable for a node that HAS
    # evidence, so a separate question fired only for it, and its absence would have told
    # the user the rest of the selection is clean. The warning is kept, unconditionally;
    # only its selectivity is gone. conflict_flag stays on the edge for Phase 1.
    CLARIFY_UNVALIDATED = (
        "Every selected direction is an unvalidated hypothesis — none has been validated "
        "against primary sources, and any of them may rest on low-quality or conflicting "
        "evidence. Confirm you want to export before validating any of them?")

    def clarify(self, intent: AnchoredIntent, graph: Graph, path: SavedPath) -> list[str]:
        """Pre-export blocking questions (FR-027). Empty list => ready to export."""
        sel = self._gather(graph, path)
        non_center = [s for s in sel if s.node.type != NodeType.CENTER]
        qs: list[str] = []
        if not non_center:
            # Branches on the user's own selection being empty, not on any node's status.
            qs.append("No direction is selected — pick at least one edge to export.")
        else:
            qs.append(self.CLARIFY_UNVALIDATED)
        if intent.clarifying_question:
            qs.append("Anchored intent is still ambiguous: " + intent.clarifying_question)
        return qs

    def export(self, intent: AnchoredIntent, graph: Graph, path: SavedPath,
               artifact_type: ArtifactType = ArtifactType.RESEARCH_BRIEF,
               approved: bool = False) -> ExportArtifact:
        sel = [s for s in self._gather(graph, path) if s.node.type != NodeType.CENTER]
        source_urls, confidence_labels, open_qs, risks = [], [], [], []
        for s in sel:
            # Key name kept for output-contract stability; carries no confidence value in Phase 0.
            confidence_labels.append(f"{s.node.label}: hypothesis — {len(s.evidence)} evidence card(s)")
            source_urls += s.urls
            # Unconditional: every direction renders as _[hypothesis]_, so every direction
            # owes a validation open-question. Gating this on NodeStatus.HYPOTHESIS made a
            # SOURCED node render as a hypothesis while contributing none.
            open_qs.append(f"Validate hypothesis: {s.node.label}")
            risks.append(f"{s.node.label} is an unvalidated hypothesis.")
        contract = {
            "original_prompt": intent.summary,
            "anchored_intent": intent.keywords,
            "selected_path": [s.node.label for s in sel],
            "evidence_summary": [c.summary for c in graph.evidence],
            "open_questions": open_qs,
            "risks_unknowns": risks,
            "recommended_next_step": "Validate these hypotheses against primary sources "
                                     "before relying on them.",
            # Same substitution the markdown gets: a machine consumer of the contract must
            # not be handed a seeded fixture as though it were a citation. Real URLs pass
            # through byte-for-byte. Phase 0 display/egress substitution — Phase 1's
            # provenance model replaces it; this is string rewriting, not a guarantee.
            "source_urls": sorted({_render_source(u) for u in source_urls}),
            "confidence_labels": confidence_labels,
        }
        renderer = {
            ArtifactType.RESEARCH_BRIEF: self._research_brief,
            ArtifactType.FEATURE_SPEC: self._feature_spec,
            ArtifactType.PRODUCT_EPIC: self._product_epic,
            ArtifactType.EXPERIMENT_PLAN: self._experiment_plan,
            ArtifactType.READING_LIST: self._reading_list,
            ArtifactType.IMPLEMENTATION_BACKLOG: self._impl_backlog,
        }[artifact_type]
        content = renderer(intent, sel, contract)
        return ExportArtifact(artifact_type=artifact_type, path_ids=[path.id],
                              content=content, output_contract=contract,
                              approved_by_user=approved)

    # --- renderers ---
    def _evidence_lines(self, s: _Selected) -> list[str]:
        out = [f"  - _Evidence ({c.claim_type.value}):_ {c.summary}" for c in s.evidence]
        out += [f"  - _Source:_ {_render_source(u)}" for u in s.urls]
        if not s.evidence:
            out.append("  - _Reasoning-only — labeled hypothesis, not presented as fact._")
        return out

    def _header(self, intent: AnchoredIntent, title: str) -> list[str]:
        return [f"# {title}", "",
                f"*Anchored intent:* {intent.summary}",
                f"*Keywords:* {', '.join(intent.keywords)}", ""]

    def _research_brief(self, intent, sel, contract):
        L = self._header(intent, "Research Brief") + ["## Selected directions", ""]
        for s in sel:
            L.append(f"### {s.node.label}  _[hypothesis]_")
            if s.edge:
                L += [f"- **Why it exists:** {s.edge.rationale}",
                      f"- **Why pursue:** {s.edge.why_pursue}"]
            L += self._evidence_lines(s) + [""]
        return "\n".join(L + self._tail(contract))

    def _feature_spec(self, intent, sel, contract):
        L = self._header(intent, "Feature Specification (draft)")
        L += ["## Problem statement",
              f"Builders need a path from \"{intent.summary}\" into an actionable, "
              "evidence-backed feature.", "",
              "## Goals", *[f"- Deliver: {s.node.label}" for s in sel], "",
              "## Non-goals",
              "- Generic brainstorming without evidence.",
              "- Auto-building code without a reviewed spec.", "",
              "## User stories"]
        for i, s in enumerate(sel, 1):
            L.append(f"- **US{i}** — As a builder, I want \"{s.node.label}\" "
                     f"so that I can act on the anchored intent. _[hypothesis]_")
        L += ["", "## Requirements"]
        for i, s in enumerate(sel, 1):
            L.append(f"- **FR-{i:03d}**: System MUST support — {s.edge.rationale if s.edge else s.node.label}")
        L += ["", "## Success metrics",
              "- Direction validated with ≥1 source before build.",
              "- No item built on an unvalidated hypothesis.", ""]
        return "\n".join(L + self._tail(contract))

    def _product_epic(self, intent, sel, contract):
        L = self._header(intent, "Product Epic (draft)")
        L += [f"**Epic:** {intent.keywords[0].title()} exploration → shippable directions", "",
              "## Child stories"]
        for i, s in enumerate(sel, 1):
            L += [f"- **Story {i}: {s.node.label}**  _[hypothesis]_",
                  f"  - Acceptance: direction is validated and demoable.",
                  *self._evidence_lines(s)]
        return "\n".join(L + [""] + self._tail(contract))

    def _experiment_plan(self, intent, sel, contract):
        L = self._header(intent, "Experiment Plan (draft)")
        for i, s in enumerate(sel, 1):
            L += [f"## Experiment {i}: {s.node.label}",
                  f"- **Hypothesis:** {s.edge.why_pursue if s.edge else s.node.label}",
                  "- **Method:** smallest test that could falsify it.",
                  "- **Metric:** signal that the direction is worth pursuing.",
                  f"- **Status of basis:** hypothesis", ""]
        return "\n".join(L + self._tail(contract))

    def _reading_list(self, intent, sel, contract):
        L = self._header(intent, "Reading List")
        any_src = False
        for s in sel:
            for c in s.evidence:
                any_src = True
                L.append(f"- **{c.claim_type.value}** — {c.summary}")
            for u in s.urls:
                L.append(f"  - {_render_source(u)}")
        if not any_src:
            L.append("- (No evidence cards yet — directions are reasoning-only hypotheses.)")
        return "\n".join(L + [""] + self._tail(contract))

    def _impl_backlog(self, intent, sel, contract):
        L = self._header(intent, "Implementation Backlog (draft)")
        for i, s in enumerate(sel, 1):
            pri = "P2"   # uniform in Phase 0; prioritisation waits on Phase 1 provenance
            L.append(f"- [{pri}] {s.node.label}  _[hypothesis]_"
                     f" — {s.edge.why_pursue if s.edge else ''}")
        return "\n".join(L + [""] + self._tail(contract))

    def _tail(self, contract) -> list[str]:
        oq = [f"- {q}" for q in contract["open_questions"]] or ["- (none)"]
        rk = [f"- {r}" for r in contract["risks_unknowns"]] or ["- (none)"]
        # export() already substituted and deduped these, and _render_source is idempotent
        # (the disclosure sentence is not a URL, so a second pass leaves it alone). Both
        # calls stay as belt-and-braces for any caller that hands _tail a raw contract.
        su = list(dict.fromkeys(f"- {_render_source(u)}" for u in contract["source_urls"])) \
            or ["- (none)"]
        cl = [f"- {c}" for c in contract["confidence_labels"]] or ["- (none)"]
        return ["## Open questions", *oq, "",
                "## Risks & unknowns", *rk, "",
                "## Evidence status", *cl, "",
                "## Recommended next step", contract["recommended_next_step"], "",
                "## Sources", *su]

    def _gather(self, graph: Graph, path: SavedPath) -> list[_Selected]:
        nodes = {n.id: n for n in graph.nodes}
        ev = {e.id: e for e in graph.evidence}
        src_url = {s.id: s.url for s in graph.sources}
        edges = {e.target: e for e in graph.edges}
        out: list[_Selected] = []
        for nid in path.node_sequence:
            n = nodes.get(nid)
            if not n:
                continue
            e = edges.get(nid)
            cards = [ev[i] for i in (e.evidence_ids if e else []) if i in ev]
            urls = [src_url[c.source_id] for c in cards if src_url.get(c.source_id)]
            out.append(_Selected(node=n, edge=e, evidence=cards, urls=urls))
        return out


# ---------------- helpers ----------------
def _render_source(url: str) -> str:
    """Render a source URL, unless it points at the seeded demo corpus (see
    _FIXTURE_HOST) — a fixture presented as a citation is fabricated provenance.
    Idempotent: FIXTURE_SOURCE_TEXT is not a URL and passes through unchanged."""
    host = url.split("://", 1)[-1].split("/", 1)[0].split("@")[-1].split(":")[0].lower()
    return FIXTURE_SOURCE_TEXT if (host == _FIXTURE_HOST or
                                   host.endswith("." + _FIXTURE_HOST)) else url


def _clean(s: str) -> str:
    return "".join(ch.lower() if ch.isalnum() or ch.isspace() else " " for ch in s)


def _tokens(s: str) -> set[str]:
    return {w for w in _clean(s).split() if w not in _STOP and len(w) > 2}


def _distance(a: str, b: str) -> float:
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return 1.0
    jac = len(ta & tb) / len(ta | tb)
    return 1.0 - jac
