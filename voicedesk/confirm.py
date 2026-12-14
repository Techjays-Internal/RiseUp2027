"""Spoken confirmation, decided in code.

When a write action is waiting, the caller's own words (speech transcript or typed text)
are classified here. The model never decides that the caller said yes: a prompt
injection or a confused model cannot confirm an action. Only short, clear replies count;
anything longer or mixed stays undecided and the agent asks again (or the caller uses
the keypad: 1 = yes, 2 = no).
"""
from __future__ import annotations

import re

YES = {
    "en": ["yes", "yeah", "yep", "ok", "okay", "sure", "confirm", "go ahead", "please do", "do it", "correct", "right"],
    "hi": ["हाँ", "हां", "जी हाँ", "जी", "ठीक है", "कर दीजिए", "कर दो", "हाँ जी", "haan", "han", "theek hai", "kar do"],
    "ml": ["ശരി", "അതെ", "ഉവ്വ്", "ചെയ്യൂ", "ചെയ്തോളൂ", "ആയിക്കോട്ടെ", "ഓക്കെ", "sheri", "athe", "uvvu", "cheyyu"],
    "ta": ["ஆம்", "ஆமாம்", "சரி", "செய்யுங்கள்", "ஓகே", "aam", "seri", "sari"],
}
NO = {
    "en": ["no", "nope", "don't", "do not", "cancel", "stop", "wait", "not now"],
    "hi": ["नहीं", "मत", "रद्द", "रुको", "nahi", "mat", "ruko"],
    "ml": ["വേണ്ട", "ഇല്ല", "നിർത്ത്", "റദ്ദാക്കൂ", "venda", "illa"],
    "ta": ["இல்லை", "வேண்டாம்", "வேண்டா", "illai", "vendam"],
}
MAX_WORDS = 6


def _has(text: str, phrases: list[str]) -> bool:
    for p in phrases:
        if p.isascii():
            if re.search(rf"(?<![a-z]){re.escape(p)}(?![a-z])", text):
                return True
        elif p in text:
            return True
    return False


def classify(text: str) -> str | None:
    """'yes', 'no' or None (unclear). No wins over yes; questions and long replies are unclear."""
    t = text.strip().lower()
    if not t or "?" in t or len(t.split()) > MAX_WORDS:
        return None
    if _has(t, [w for ws in NO.values() for w in ws]):
        return "no"
    if _has(t, [w for ws in YES.values() for w in ws]):
        return "yes"
    return None
