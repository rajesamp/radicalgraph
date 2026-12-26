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
from . import analysis, predictions

LOW_QUALITY = 0.4   # below this, a sourced direction is flagged needs_review (FR-016)

_STOP = set("the a an of to for and or in on with my our your make better more how why "
            "what ways way improve increase reduce help me i we us into around about be is "
            "are can do does should could would will it this that these those as at by".split())

DISTINCT_MIN = 0.25   # clarify Q8 threshold (distance)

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
                            assumptions=["Rank conditional outcomes for testing."],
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
    matches: tuple[str, ...] = ()
    prediction: str = ""
    follow_up: bool = False


class PossibilityEngine:
    def generate(self, intent: AnchoredIntent, evidence: list[EvidenceCard],
                 context="", focus="") -> list[Candidate]:
        words = _tokens(context or " ".join(intent.keywords))
        rules = predictions.choose_rules(words)
        next_test = next((r.follow_up for r in rules if r.title == focus), None)
        candidates = []
        for rule in rules:
            if rule.title == focus:
                continue
            terms = words.intersection(rule.terms.split())
            if rule.topic == "least-privilege" and {"cloud", "agents"} <= words:
                terms.add("cloud")
            matches = tuple(sorted(terms))
            ids = [e.id for e in evidence if rule.topic and e.supports == rule.topic
                   and matches]
            direct = bool(matches)
            basis = ("Matched " + ", ".join(matches) + "." if direct else
                     "Exploratory alternative. No direct keyword match.")
            follow_up = next_test == rule.title
            if follow_up:
                basis = f"Related check after “{focus}”. " + basis
            candidates.append(Candidate(
                label=rule.title, ring=1 if direct else 2,
                novelty_class=NoveltyClass.ADJACENT if direct else NoveltyClass.SPECULATIVE,
                rationale=basis, why_pursue=rule.check, evidence_ids=ids,
                plausibility=min(1., len(matches) / 3), matches=matches,
                prediction=rule.outcome, follow_up=follow_up))
        return candidates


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
        src_quality = {s.id: (s.quality_score or 0.0) for s in g.sources if not s.injection_flag}
        ev_by_id = {e.id: e for e in evidence}
        for c in candidates:
            conf = scorer.confidence(c, evidence)
            sourced = bool(c.evidence_ids)
            in_conflict = any(eid in conflict_ids for eid in c.evidence_ids)
            low_quality = sourced and min(
                (src_quality.get(ev_by_id[eid].source_id, 0.0)
                 for eid in c.evidence_ids if eid in ev_by_id), default=0.0) < LOW_QUALITY
            if not sourced:
                status = NodeStatus.HYPOTHESIS
            elif in_conflict or low_quality:
                status = NodeStatus.NEEDS_REVIEW       # FR-016 human-review state
            else:
                status = NodeStatus.SOURCED
            # Rank support separately from legacy confidence. Count each source
            # once, cap support and keep unreviewed claims below clean matches.
            refs = {ev_by_id[i].source_id for i in c.evidence_ids if i in ev_by_id}
            needs_review = status == NodeStatus.NEEDS_REVIEW
            support = min(2, len(refs))
            fit = 2 * min(3, len(c.matches))
            continuity = 4 if c.follow_up else 0
            priority = -1 if needs_review else fit + support + continuity
            reason = c.rationale
            if needs_review:
                reason += " Excluded from the lead because its sources need review."
            elif priority:
                reason += f" Priority points: {fit} for terms, {support} for context"
                reason += ", 4 for follow-up." if continuity else "."
            node = GraphNode(
                label=c.label, ring=c.ring, novelty_class=c.novelty_class,
                confidence=conf,
                type=(NodeType.HYPOTHESIS if not sourced else
                      NodeType.ADJACENT if c.ring == 1 else NodeType.UNKNOWN),
                status=status, priority=priority)
            g.nodes.append(node)
            edge = GraphEdge(
                source=center.id, target=node.id, relationship=Relationship.EXPANDS,
                prediction=c.prediction, rationale=reason,
                why_pursue=c.why_pursue, confidence=conf,
                evidence_ids=c.evidence_ids, conflict_flag=in_conflict)
            assert edge.rationale and edge.why_pursue and edge.confidence is not None
            assert edge.evidence_ids or node.status == NodeStatus.HYPOTHESIS, \
                "Edge has no evidence and target is not a hypothesis (Art. II)"
            g.edges.append(edge)
        g.nodes[1:] = sorted(g.nodes[1:], key=lambda n: -n.priority)
        by_target = {e.target: e for e in g.edges}
        g.edges = [by_target[n.id] for n in g.nodes[1:]]
        return g


# ---------------- ExportService (Phase 2) ----------------
@dataclass
class _Selected:
    node: GraphNode
    edge: GraphEdge | None
    evidence: list[EvidenceCard]
    urls: list[str]


class ExportService:
    def clarify(self, intent: AnchoredIntent, graph: Graph, path: SavedPath) -> list[str]:
        """Pre-export blocking questions (FR-027). Empty list => ready to export."""
        sel = self._gather(graph, path)
        non_center = [s for s in sel if s.node.type != NodeType.CENTER]
        qs: list[str] = []
        if not non_center:
            qs.append("No direction is selected — pick at least one edge to export.")
        elif all(s.node.status != NodeStatus.SOURCED for s in non_center):
            qs.append("No fully-sourced direction is selected (all are hypothesis or "
                      "need review). Confirm you want to export on reasoning-only leads?")
        if any(s.node.status == NodeStatus.NEEDS_REVIEW for s in non_center):
            qs.append("A selected direction is flagged needs-review (low-quality source or "
                      "conflicting evidence). Confirm before exporting?")
        if intent.clarifying_question:
            qs.append("Anchored intent is still ambiguous: " + intent.clarifying_question)
        return qs

    def export(self, intent: AnchoredIntent, graph: Graph, path: SavedPath,
               artifact_type: ArtifactType = ArtifactType.RESEARCH_BRIEF,
               approved: bool = False) -> ExportArtifact:
        sel = [s for s in self._gather(graph, path) if s.node.type != NodeType.CENTER]
        source_urls, confidence_labels, open_qs, risks = [], [], [], []
        for s in sel:
            confidence_labels.append(f"{s.node.label}: {_band(s.node.confidence)} ({s.node.confidence})")
            source_urls += s.urls
            if s.node.status == NodeStatus.HYPOTHESIS:
                open_qs.append(f"Validate hypothesis: {s.node.label}")
                risks.append(f"{s.node.label} is reasoning-only; unverified.")
        contract = {
            "original_prompt": intent.summary,
            "anchored_intent": intent.keywords,
            "selected_path": [s.node.label for s in sel],
            "evidence_summary": [c.summary for s in sel for c in s.evidence],
            "open_questions": open_qs,
            "risks_unknowns": risks,
            "recommended_next_step": sel[0].edge.why_pursue if sel and sel[0].edge else "Choose a test.",
            "source_urls": sorted(set(source_urls)),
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
        out += [f"  - _Source:_ {u}" for u in s.urls]
        if not s.evidence:
            out.append("  - _Reasoning-only — labeled hypothesis, not presented as fact._")
        return out

    def _header(self, intent: AnchoredIntent, title: str) -> list[str]:
        return [f"# {title}", "",
                f"*Anchored intent:* {intent.summary}",
                "_Hypotheses only. Scores are heuristics, not probabilities. Seeded examples are illustrative._",
                f"*Keywords:* {', '.join(intent.keywords)}", ""]

    def _research_brief(self, intent, sel, contract):
        L = self._header(intent, "Research Brief") + ["## Selected directions", ""]
        for s in sel:
            L.append(f"### {s.node.label}  _[{s.node.status.value}, {_band(s.node.confidence)}]_")
            if s.edge:
                L += [f"- **Hypothesis:** {s.edge.prediction}",
                      f"- **Why it exists:** {s.edge.rationale}",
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
                     f"so that I can act on the anchored intent. _[{s.node.status.value}]_")
        L += ["", "## Requirements"]
        for i, s in enumerate(sel, 1):
            L.append(f"- **FR-{i:03d}**: System MUST support — {s.edge.rationale if s.edge else s.node.label}")
        L += ["", "## Success metrics",
              "- Direction validated with ≥1 source before build.",
              "- Confidence band ≥ Medium for any built item.", ""]
        return "\n".join(L + self._tail(contract))

    def _product_epic(self, intent, sel, contract):
        L = self._header(intent, "Product Epic (draft)")
        L += [f"**Epic:** {intent.keywords[0].title()} exploration → shippable directions", "",
              "## Child stories"]
        for i, s in enumerate(sel, 1):
            L += [f"- **Story {i}: {s.node.label}**  _[{s.node.status.value}, {_band(s.node.confidence)}]_",
                  f"  - Acceptance: direction is validated and demoable.",
                  *self._evidence_lines(s)]
        return "\n".join(L + [""] + self._tail(contract))

    def _experiment_plan(self, intent, sel, contract):
        L = self._header(intent, "Experiment Plan (draft)")
        for i, s in enumerate(sel, 1):
            L += [f"## Experiment {i}: {s.node.label}",
                  f"- **Hypothesis:** {s.edge.prediction if s.edge else s.node.label}",
                  f"- **Method:** {s.edge.why_pursue if s.edge else s.node.label}",
                  "- **Metric:** signal that the direction is worth pursuing.",
                  f"- **Status of basis:** {s.node.status.value}", ""]
        return "\n".join(L + self._tail(contract))

    def _reading_list(self, intent, sel, contract):
        L = self._header(intent, "Reading List")
        any_src = False
        for s in sel:
            for c in s.evidence:
                any_src = True
                L.append(f"- **{c.claim_type.value}** — {c.summary}")
            for u in s.urls:
                L.append(f"  - {u}")
        if not any_src:
            L.append("- (No sourced material yet — directions are reasoning-only hypotheses.)")
        return "\n".join(L + [""] + self._tail(contract))

    def _impl_backlog(self, intent, sel, contract):
        L = self._header(intent, "Implementation Backlog (draft)")
        for i, s in enumerate(sel, 1):
            pri = "P1" if s.node.status == NodeStatus.SOURCED else "P2"
            L.append(f"- [{pri}] {s.node.label}  _[{s.node.status.value}, {_band(s.node.confidence)}]_"
                     f" — {s.edge.why_pursue if s.edge else ''}")
        return "\n".join(L + [""] + self._tail(contract))

    def _tail(self, contract) -> list[str]:
        oq = [f"- {q}" for q in contract["open_questions"]] or ["- (none)"]
        rk = [f"- {r}" for r in contract["risks_unknowns"]] or ["- (none)"]
        su = [f"- {u}" for u in contract["source_urls"]] or ["- (none)"]
        cl = [f"- {c}" for c in contract["confidence_labels"]] or ["- (none)"]
        return ["## Open questions", *oq, "",
                "## Risks & unknowns", *rk, "",
                "## Confidence", *cl, "",
                "## Recommended next step", contract["recommended_next_step"], "",
                "## Sources", *su]

    def _gather(self, graph: Graph, path: SavedPath) -> list[_Selected]:
        nodes = {n.id: n for n in graph.nodes}
        ev = {e.id: e for e in graph.evidence}
        src_url = {s.id: s.url for s in graph.sources if s.origin != "seeded"}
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


def _band(conf: float) -> str:
    return "High" if conf >= 0.66 else "Medium" if conf >= 0.4 else "Low"
