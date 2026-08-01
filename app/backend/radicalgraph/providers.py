"""Providers — pluggable research backends (Phase 1 + Phase 3 hardening).

Two implementations share one `retrieve(query) -> list[ResearchSource]` + `evidence()`
interface:

- **OfflineResearchProvider** — seeded AI-security corpus, runs with no network/keys.
- **LiveResearchProvider** — adapter around an injected `search_fn(query)->[{title,url,text}]`
  (a real web/RAG search in production). It runs every result through the Phase-3 pipeline:
  safety scan (drop injected content) → source allow-list scoring → claim classification.

Both return content tagged untrusted (Art. VII). Flagged content is excluded from the
instruction context (threat-model T1).
"""
from __future__ import annotations
from .models import ResearchSource, EvidenceCard, ClaimType
from . import safety, analysis

_CORPUS: dict[str, list[tuple]] = {
    "identity": [("Workload identity federation for agents", "https://example.org/workload-identity",
        "Short-lived, attested workload identities reduce blast radius vs static keys.",
        ClaimType.FACT, 0.85)],
    "injection": [("Indirect prompt injection in tool-using agents", "https://example.org/indirect-injection",
        "Untrusted retrieved content can steer tool selection before any guard fires.",
        ClaimType.FACT, 0.9)],
    "metadata": [("Cloud metadata as an exfil pivot", "https://example.org/imds-exfil",
        "169.254.169.254 turns local compromise into cloud-account compromise.",
        ClaimType.FACT, 0.88)],
    "supply": [("Install-time execution dominates package attacks", "https://example.org/supply-chain",
        "postinstall / node-gyp / .pth run before any runtime guard.",
        ClaimType.FACT, 0.86)],
    "least-privilege": [("Least privilege for agent service accounts", "https://example.org/least-priv",
        "Per-service accounts and default-deny egress contain agent compromise.",
        ClaimType.INTERPRETATION, 0.8)],
    "audit": [("Tamper-evident agent audit logs", "https://example.org/worm-audit",
        "HMAC-chained WORM logs make single-entry tampering detectable.",
        ClaimType.INTERPRETATION, 0.78)],
    "egress": [("Default-deny egress for agents", "https://example.org/egress",
        "Allowlisted domains can still be covert channels; evaluate each.",
        ClaimType.INTERPRETATION, 0.79)],
}


class OfflineResearchProvider:
    name = "offline-seeded-corpus"

    def retrieve(self, query: str) -> list[ResearchSource]:
        q = query.lower()
        out: list[ResearchSource] = []
        self._evidence: list[EvidenceCard] = []
        for key, items in _CORPUS.items():
            if key in q or any(tok in q for tok in key.split("-")):
                for title, url, summary, ctype, quality in items:
                    scan = safety.scan(summary)
                    allowed, score, _reason = analysis.score_source(url)
                    src = ResearchSource(title=title, url=url, origin="web",
                                         quality_score=score,
                                         injection_flag=scan["flagged"] or not allowed)
                    out.append(src)
                    if src.injection_flag:            # excluded from instruction context
                        continue
                    self._evidence.append(EvidenceCard(
                        source_id=src.id, summary=scan["sanitized"],
                        claim_type=ctype, supports=key, confidence=score))
        return out

    def evidence(self) -> list[EvidenceCard]:
        return getattr(self, "_evidence", [])


class LiveResearchProvider:
    """Production adapter. `search_fn(query) -> [{title,url,text}]` is injected so this is
    testable offline with a fake and wired to real search in production."""
    name = "live-search"

    def __init__(self, search_fn):
        self.search_fn = search_fn

    def retrieve(self, query: str) -> list[ResearchSource]:
        out: list[ResearchSource] = []
        self._evidence: list[EvidenceCard] = []
        topic = query.lower().split()[0] if query.split() else query
        for r in self.search_fn(query) or []:
            scan = safety.scan(r.get("text", ""))
            allowed, score, _reason = analysis.score_source(r.get("url"))
            src = ResearchSource(title=r.get("title", "untitled"), url=r.get("url"),
                                 origin="web", quality_score=score,
                                 injection_flag=scan["flagged"] or not allowed)
            out.append(src)
            if src.injection_flag:                    # drop injected/denied content
                continue
            clean = scan["sanitized"]
            # Weak-signal text is kept but capped below engines.LOW_QUALITY so the node
            # surfaces as needs_review — visible to a human instead of silently trusted
            # or (as before) silently discarded.
            confidence = min(score, 0.35) if scan.get("suspect") else score
            if scan.get("suspect"):
                src.quality_score = confidence
            self._evidence.append(EvidenceCard(
                source_id=src.id, summary=clean,
                claim_type=analysis.classify_claim(clean),
                supports=topic, confidence=confidence))
        return out

    def evidence(self) -> list[EvidenceCard]:
        return getattr(self, "_evidence", [])


def corpus_keys() -> list[str]:
    return list(_CORPUS.keys())
