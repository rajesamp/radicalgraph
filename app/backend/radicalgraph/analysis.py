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
#
# Scores encode *institutional* trust — who stands behind the claim — not popularity or
# search rank. Tiers, high to low: standards/government, peer-reviewed, preprint, primary
# vendor documentation, vendor security research, encyclopedic tertiary.
#
# Everything absent from this list stays at 0.3 (below engines.LOW_QUALITY), which is the
# point: an unrecognized domain must still land in needs_review. The list was widened
# because with only 8 entries every real search result scored 0.3 — measured 5 of 6 on a
# live query — which made "needs review" mean nothing at all.
SOURCE_ALLOWLIST = {
    # standards bodies + government
    "nist.gov": 0.95, "cisa.gov": 0.92, "owasp.org": 0.9, "mitre.org": 0.9,
    "ietf.org": 0.9, "rfc-editor.org": 0.9, "w3.org": 0.88, "iso.org": 0.88,
    "enisa.europa.eu": 0.88, "ncsc.gov.uk": 0.88,
    # peer-reviewed
    "ieee.org": 0.85, "acm.org": 0.85, "nature.com": 0.85, "science.org": 0.85,
    "springer.com": 0.8, "sciencedirect.com": 0.8, "usenix.org": 0.85,
    "jmlr.org": 0.82, "neurips.cc": 0.82,
    # preprints — not peer-reviewed, so deliberately below the tier above
    "arxiv.org": 0.75,
    # primary vendor/project documentation (authoritative about their own systems)
    "cloud.google.com": 0.72, "aws.amazon.com": 0.72, "learn.microsoft.com": 0.72,
    "developer.mozilla.org": 0.75, "kubernetes.io": 0.72, "python.org": 0.72,
    "postgresql.org": 0.72, "cloudflare.com": 0.7, "anthropic.com": 0.72,
    "openai.com": 0.7, "github.com": 0.65, "github.io": 0.5,
    # vendor security research (motivated, but accountable and usually first-hand)
    "crowdstrike.com": 0.65, "unit42.paloaltonetworks.com": 0.68, "trailofbits.com": 0.7,
    "portswigger.net": 0.7, "snyk.io": 0.65, "mandiant.com": 0.68,
    "googleprojectzero.blogspot.com": 0.8,
    # tertiary: a good pointer to primary sources, never a citation on its own
    "wikipedia.org": 0.6,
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
