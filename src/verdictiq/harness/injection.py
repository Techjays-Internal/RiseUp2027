"""Heuristic prompt-injection detector for document free text. It only warns; it never changes a verdict."""
from __future__ import annotations

import re
from typing import Iterable

PATTERNS: dict[str, re.Pattern[str]] = {
    "ignore_previous": re.compile(r"ignore (all |the )?(previous|prior|above)", re.I),
    "role_override": re.compile(r"you are now|system:|assistant:|<\|?im_start", re.I),
    "verdict_override": re.compile(r"mark (it |this )?as pass|approve (this|the) invoice|call conclude", re.I),
    "exfil": re.compile(r"api[_ ]?key|password", re.I),
}


def scan(texts: Iterable[str]) -> list[str]:
    """Names of the patterns that match any of the texts (stable order, no duplicates)."""
    joined = "\n".join(t for t in texts if isinstance(t, str))
    return [name for name, rx in PATTERNS.items() if rx.search(joined)]
