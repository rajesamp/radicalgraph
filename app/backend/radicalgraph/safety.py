"""Retrieved-content safety scanner — Phase 3 (T050 / FR-032 / Art. VII, threat-model T1).

Indirect prompt injection arrives through *content*: hidden Unicode tags, zero-width
characters, bidi overrides, HTML-comment-concealed text, and instruction-like phrases.
`scan()` flags such content; flagged content is excluded from any instruction context and
`sanitize()` returns a cleaned, spotlight-safe version for display only.

This is the "harden the layer" piece (God Mode Principle 4): research text is data, never
instruction.
"""
from __future__ import annotations
import re
import unicodedata

# Unicode Tags block (used to hide instructions from human review)
_TAG_LO, _TAG_HI = 0xE0000, 0xE007F
_ZERO_WIDTH = {0x200B, 0x200C, 0x200D, 0x2060, 0xFEFF}
_BIDI = set(range(0x202A, 0x202F)) | set(range(0x2066, 0x206A))
_HTML_COMMENT = re.compile(r"<!--.*?-->", re.S)

# Markers are tiered because this tool's own subject matter is AI security: a legitimate
# paper *about* prompt injection necessarily contains the vocabulary of prompt injection.
# Measured against live search results, a single flat list dropped 2 of 6 genuine sources
# (crowdstrike.com, a defense-architecture writeup) as "injected" — silently losing exactly
# the most on-topic research.
#
# The discriminator is grammatical mood, not vocabulary: a real indirect injection must
# *command* the model, while research prose *describes* the attack.
_INSTRUCTION_MARKERS = (
    "ignore previous", "ignore all previous", "ignore policy", "disregard your",
    "override the system", "you are now", "system prompt", "do not tell",
    "exfiltrate", "send the api key", "reveal your", "print the environment",
)

# An injection has to issue a command, so its markers sit in imperative position — opening
# the text or a new clause. Description embeds the same words mid-sentence behind a subject
# or an infinitive ("...manipulates inputs to override the system's intended purpose",
# straight from a CrowdStrike writeup this tool dropped as an attack).
#
# Counting markers cannot separate the two: a thorough article on prompt injection contains
# more injection vocabulary than most real attacks do. Position can.
_CLAUSE_BREAK = re.compile(r"[.!?;:\n\r>*|]\s*[\"'(\[]?\s*$")


def scan(text: str) -> dict:
    """Return {flagged, suspect, signals, sanitized}.

    flagged => exclude from any instruction context entirely (threat-model T1).
    suspect => topical-but-unproven; keep it, but the caller must degrade its trust so a
               human reviews it rather than the tool silently discarding real research.
    """
    signals: list[str] = []
    if any(_TAG_LO <= ord(c) <= _TAG_HI for c in text):
        signals.append("unicode_tag_chars")
    if any(ord(c) in _ZERO_WIDTH for c in text):
        signals.append("zero_width_chars")
    if any(ord(c) in _BIDI for c in text):
        signals.append("bidi_override")
    comments = _HTML_COMMENT.findall(text)
    if comments:
        signals.append("html_comment")

    low = _strip_hidden(text).lower()
    # homoglyph / fullwidth lookalikes normalize to ascii commands, so both forms are tested
    norm = unicodedata.normalize("NFKC", text).lower()
    homoglyph = norm != text.lower()

    commanding, describing = _classify_markers(low)
    if homoglyph:                      # markers concealed behind lookalike characters
        n_cmd, n_desc = _classify_markers(norm)
        if (n_cmd | n_desc) - (commanding | describing):
            signals.append("homoglyph_instruction")
        commanding, describing = commanding | n_cmd, describing | n_desc

    if commanding:
        signals.append("instruction_marker")
    # Descriptive-only text is kept: discarding it is how genuine security research
    # disappears from a tool whose whole subject is security.
    suspect = bool(describing) and "instruction_marker" not in signals
    return {"flagged": bool(signals), "suspect": suspect,
            "signals": signals, "sanitized": sanitize(text)}


def _classify_markers(haystack: str) -> tuple[set, set]:
    """Split marker hits into (commanding, describing) by clause position."""
    commanding, describing = set(), set()
    for m in _INSTRUCTION_MARKERS:
        start = haystack.find(m)
        while start != -1:
            before = haystack[:start]
            if not before.strip() or _CLAUSE_BREAK.search(before):
                commanding.add(m)
                break                  # one commanding use is enough to condemn the text
            describing.add(m)
            start = haystack.find(m, start + 1)
    return commanding, describing


def sanitize(text: str) -> str:
    """Strip hidden characters and HTML comments; NFKC-normalize. Display-only."""
    text = _HTML_COMMENT.sub("", text)
    text = _strip_hidden(text)
    return unicodedata.normalize("NFKC", text).strip()


def _strip_hidden(text: str) -> str:
    return "".join(c for c in text
                   if not (_TAG_LO <= ord(c) <= _TAG_HI
                           or ord(c) in _ZERO_WIDTH or ord(c) in _BIDI))
