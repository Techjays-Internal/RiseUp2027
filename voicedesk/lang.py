"""Script detection from Unicode ranges. Exact and dependency-free.

Spoken Indian languages come back from speech recognition in their native script,
so the script of a reply tells us which language the agent actually spoke.
"""
from __future__ import annotations

SCRIPT_RANGES = {
    "malayalam": (0x0D00, 0x0D7F),
    "devanagari": (0x0900, 0x097F),
    "tamil": (0x0B80, 0x0BFF),
    "telugu": (0x0C00, 0x0C7F),
    "kannada": (0x0C80, 0x0CFF),
    "bengali": (0x0980, 0x09FF),
    "gujarati": (0x0A80, 0x0AFF),
    "gurmukhi": (0x0A00, 0x0A7F),
    "odia": (0x0B00, 0x0B7F),
}

# Language code -> script used when that language is spoken and transcribed.
LANGUAGE_SCRIPT = {
    "ml": "malayalam", "hi": "devanagari", "mr": "devanagari", "ta": "tamil",
    "te": "telugu", "kn": "kannada", "bn": "bengali", "gu": "gujarati",
    "pa": "gurmukhi", "or": "odia", "en": "latin",
}


def script_counts(text: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for ch in text:
        if not ch.isalpha():
            continue
        cp = ord(ch)
        name = "latin" if ch.isascii() else next(
            (s for s, (lo, hi) in SCRIPT_RANGES.items() if lo <= cp <= hi), "other")
        counts[name] = counts.get(name, 0) + 1
    return counts


def detect_script(text: str) -> str | None:
    """Dominant script of the text, ignoring digits and punctuation. Indic scripts win
    over Latin when both are present in quantity, because replies in Indian languages
    often carry English words (bill, meter, UPI)."""
    counts = script_counts(text)
    if not counts:
        return None
    indic = {k: v for k, v in counts.items() if k not in {"latin", "other"}}
    if indic:
        best = max(indic, key=indic.get)
        if indic[best] >= 0.3 * sum(counts.values()):
            return best
    return max(counts, key=counts.get)


def language_for_script(script: str | None, supported: list[str]) -> str | None:
    """Map a script back to a supported language code (first match wins)."""
    if script is None:
        return None
    for code in supported:
        if LANGUAGE_SCRIPT.get(code) == script:
            return code
    return None
