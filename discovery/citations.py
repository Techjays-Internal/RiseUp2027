"""Check that a citation points at a real line that actually says the quoted text."""
from __future__ import annotations

import re

from discovery.documents import Bundle
from discovery.schemas import Citation

MIN_QUOTE_CHARS = 8
LINE_TOLERANCE = 1


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().lower()


def validate_citation(bundle: Bundle, c: Citation) -> tuple[bool, str]:
    doc = bundle.docs.get(c.doc_id)
    if doc is None:
        return False, f"unknown doc '{c.doc_id}'"
    if not 1 <= c.line <= len(doc.lines):
        return False, f"line out of range: {c.line} (doc has {len(doc.lines)} lines)"
    quote = _norm(c.quote)
    if len(quote) < MIN_QUOTE_CHARS:
        return False, f"empty quote (under {MIN_QUOTE_CHARS} chars)"
    lo, hi = max(1, c.line - LINE_TOLERANCE), min(len(doc.lines), c.line + LINE_TOLERANCE)
    if any(quote in _norm(doc.line(n)) for n in range(lo, hi + 1)):
        return True, "ok"
    return False, f"quote not found near {c.doc_id}:{c.line}"
