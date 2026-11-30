"""Fuzzy product matching between a buyer's item names and a seller's catalog."""

from __future__ import annotations

from difflib import SequenceMatcher

from app.utils.marketplace_parse import norm_key


def score(query: str, product: str) -> float:
    """0..1 similarity: character ratio blended with word overlap (order-insensitive)."""
    a, b = norm_key(query), norm_key(product)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    ratio = SequenceMatcher(None, a, b).ratio()
    wa, wb = set(a.split()), set(b.split())
    overlap = len(wa & wb) / len(wa | wb)
    contained = 1.0 if (a in b or b in a) else 0.0
    return round(max(ratio, 0.55 * overlap + 0.45 * ratio, 0.85 * contained), 3)


def search(query: str, items: list[dict], limit: int = 5, threshold: float = 0.45) -> list[dict]:
    """Best catalog candidates for `query` (items need 'product'), best first."""
    scored = [{**it, "match_score": score(query, it["product"])} for it in items]
    scored = [s for s in scored if s["match_score"] >= threshold]
    return sorted(scored, key=lambda s: s["match_score"], reverse=True)[:limit]
