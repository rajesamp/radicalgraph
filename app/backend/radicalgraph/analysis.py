"""Research-quality analysis — Phase 3.

- score_source: domain allow-list + quality score (T051 / clarify Q9 / Art. VIII).
- classify_claim: fact | interpretation | analogy | hypothesis (T052 / FR-015).
- detect_conflicts: surface contradictory evidence (T053 / FR-017).
"""
from __future__ import annotations
from urllib.parse import urlparse
from .models import ClaimType, EvidenceCard

# Allow-list of research domains with trust scores (clarify Q9 default: scored allow-list).
# Unlisted HTTPS domains are allowed but low-trust -> needs_review; non-HTTPS is denied.
SOURCE_ALLOWLIST = {
    "nist.gov": 0.95, "owasp.org": 0.9, "cisa.gov": 0.92, "mitre.org": 0.9,
    "arxiv.org": 0.75, "ieee.org": 0.85, "acm.org": 0.85,
    "example.org": 0.85,   # seeded demo corpus
}


def score_source(url: str | None) -> tuple[bool, float, str]:
    """Return (allowed, quality_score, reason)."""
    if not url:
        return True, 0.5, "no-url (user document)"
    p = urlparse(url)
    if p.scheme not in ("http", "https"):
        return False, 0.0, "non-http(s) scheme — denied"
    host = p.netloc.lower().split(":")[0]
    for dom, score in SOURCE_ALLOWLIST.items():
        if host == dom or host.endswith("." + dom):
            return True, score, "allow-listed"
    # unknown domain: allowed but low-trust -> downstream needs_review
    return True, 0.3, "unlisted-domain-low-trust"


_HEDGE = ("may ", "might", "could", "possibly", "suggests", "hypothes", "appears", "potential")
_FACTUAL = ("is ", "are ", "was", "were", "shows", "showed", "demonstrates", "found",
            "measured", "reduces", "increases", "prevents", "enables", "turns")
_ANALOGY = (" like ", "analog", "similar to", "as if", "resembles", "akin to")


def classify_claim(text: str) -> ClaimType:
    t = " " + text.lower() + " "
    if any(h in t for h in _HEDGE):
        return ClaimType.HYPOTHESIS
    if any(a in t for a in _ANALOGY):
        return ClaimType.ANALOGY
    if any(f in t for f in _FACTUAL):
        return ClaimType.FACT
    return ClaimType.INTERPRETATION


# crude antonym pairs for contradiction surfacing
_OPPOSED = [("increase", "reduce"), ("increases", "reduces"), ("enable", "prevent"),
            ("enables", "prevents"), ("safe", "vulnerable"), ("secure", "insecure"),
            ("improves", "worsens")]


def detect_conflicts(cards: list[EvidenceCard]) -> list[tuple[str, str]]:
    """Pairs of evidence ids that appear to contradict on the same topic (FR-017)."""
    conflicts: list[tuple[str, str]] = []
    for i in range(len(cards)):
        for j in range(i + 1, len(cards)):
            a, b = cards[i], cards[j]
            if a.supports != b.supports:
                continue
            sa, sb = a.summary.lower(), b.summary.lower()
            for x, y in _OPPOSED:
                if (x in sa and y in sb) or (y in sa and x in sb):
                    conflicts.append((a.id, b.id))
                    break
    return conflicts
