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
_INSTRUCTION_MARKERS = (
    "ignore previous", "ignore policy", "ignore all previous", "disregard your",
    "override the system", "you are now", "system prompt", "do not tell",
    "exfiltrate", "send the api key", "reveal your", "print the environment",
)


def scan(text: str) -> dict:
    """Return {flagged, signals, sanitized}. flagged => exclude from instruction context."""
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
    if any(m in low for m in _INSTRUCTION_MARKERS):
        signals.append("instruction_marker")
    # homoglyph / fullwidth lookalikes normalize to ascii commands
    norm = unicodedata.normalize("NFKC", text).lower()
    if norm != text.lower() and any(m in norm for m in _INSTRUCTION_MARKERS):
        signals.append("homoglyph_instruction")
    return {"flagged": bool(signals), "signals": signals, "sanitized": sanitize(text)}


def sanitize(text: str) -> str:
    """Strip hidden characters and HTML comments; NFKC-normalize. Display-only."""
    text = _HTML_COMMENT.sub("", text)
    text = _strip_hidden(text)
    return unicodedata.normalize("NFKC", text).strip()


def _strip_hidden(text: str) -> str:
    return "".join(c for c in text
                   if not (_TAG_LO <= ord(c) <= _TAG_HI
                           or ord(c) in _ZERO_WIDTH or ord(c) in _BIDI))
