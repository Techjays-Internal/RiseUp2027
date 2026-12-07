"""Grocery watchlist: the items the agent keeps stocked, with target levels and Swiggy matching hints."""

import math
import re


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "item"


def keywords(text: str) -> list[str]:
    return [w.strip().lower() for w in re.split(r"[,\n]", text or "") if w.strip()]


def normalize(items) -> list[dict]:
    if not isinstance(items, list) or not items:
        raise ValueError("The grocery list needs at least one item")
    out, seen = [], set()
    for raw in items:
        if not isinstance(raw, dict):
            raise ValueError("Invalid grocery item")
        name = str(raw.get("name", "")).strip()
        if not name:
            raise ValueError("Every grocery item needs a name")
        item_id = _slug(str(raw.get("id") or name))
        while item_id in seen:
            item_id += "-2"
        seen.add(item_id)
        try:
            target = int(raw.get("target", 1))
            th = raw.get("threshold")
            threshold = target - 1 if th in (None, "") else int(th)
            units = int(raw.get("units_per_pack", 1))
            mock = int(raw.get("mock_count", target))
        except (TypeError, ValueError):
            raise ValueError(f"{name}: target, threshold, units per pack and mock count must be whole numbers")
        if target < 1:
            raise ValueError(f"{name}: target must be at least 1")
        if not 0 <= threshold < target:
            raise ValueError(f"{name}: reorder threshold must be between 0 and target - 1")
        if units < 1:
            raise ValueError(f"{name}: units per pack must be at least 1")
        out.append({
            "id": item_id,
            "name": name,
            "search_query": str(raw.get("search_query") or name).strip(),
            "match": str(raw.get("match") or "").strip(),
            "exclude": str(raw.get("exclude") or "").strip(),
            "size": str(raw.get("size") or "").strip(),
            "units_per_pack": units,
            "target": target,
            "threshold": threshold,
            "mock_count": max(0, mock),
        })
    return out


def packs_needed(item: dict, units_needed: int) -> int:
    return math.ceil(units_needed / item["units_per_pack"])
