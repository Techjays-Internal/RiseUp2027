"""Pure inventory rules - no database, no LLM. Used by the agent tools and by the server."""

import re

from ..watchlist import keywords


def assess(observation: dict, watchlist: list[dict], min_confidence: float) -> list[dict]:
    """One fridge scan vs the grocery list. A count is trusted only if the photo is usable and the
    model is confident; untrusted items are never ordered (they go to 'rescan')."""
    vis = observation.get("image_visibility", "clear")
    by_id = {i.get("id"): i for i in observation.get("items", [])}
    rows = []
    for w in watchlist:
        det = by_id.get(w["id"]) or {}
        qty = det.get("quantity")
        conf = float(det.get("confidence") or 0)
        if vis == "poor":
            trusted, note = False, "photo too dark/blurred to count - rescan"
        elif qty is None:
            trusted, note = False, "not reported by the vision model - rescan"
        elif conf < min_confidence:
            trusted, note = False, f"low confidence {conf:.2f} (< {min_confidence}) - rescan"
        elif hidden_shortage(det, w):
            trusted, note = False, HIDDEN_NOTE
        else:
            trusted, note = True, ""
        low = trusted and qty <= w["threshold"]
        rows.append({
            "item_id": w["id"], "name": w["name"], "detected": qty, "confidence": round(conf, 2),
            "trusted": trusted, "target": w["target"], "reorder_at_or_below": w["threshold"],
            "need_units": max(0, w["target"] - qty) if low else 0, "note": note,
        })
    return rows


HIDDEN_NOTE = "more may be hidden behind the front row - rescan from above or the side"


def hidden_shortage(det: dict, item: dict) -> bool:
    """A low count the vision model says may be hiding a back row: don't order on it. Only matters when
    the count would trigger a reorder; a well-stocked count with a hidden back row is still well stocked."""
    qty = det.get("quantity")
    return bool(det.get("possibly_hidden")) and qty is not None and qty <= item["threshold"]


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "item"


def _sing(w: str) -> str:
    return w[:-1] if len(w) > 3 and w.endswith("s") else w


def find_list_item(name: str, watchlist: list[dict]) -> dict | None:
    """Match a requested name to a grocery-list item ('coke' -> Coca-Cola via its match words).
    Every word of the request must belong to the item, so 'apple juice' is NOT the Apples item, 'coke zero'
    is not Coca-Cola and 'egg noodles' is not Eggs: those become separate extra items."""
    from .matching import FILLER, tokens
    want = [w for w in tokens(name) if w not in FILLER]
    if not want:
        return None
    for w in watchlist:
        vocab = set(tokens(" ".join([w["name"], w["id"], w.get("search_query", ""), w.get("match", "")]))) - FILLER
        if all(t in vocab for t in want):
            return w
    return None


_SIZE = re.compile(r"(\d+(?:\.\d+)?)\s*(ml|l|ltr|litre|liter|litres|g|gm|kg)\b")
_INTENT = re.compile(r"\b(add|order|buy|get|needs?|needed|want|wanted|bring|require[sd]?|send)\b"
                     r"|^\s*\d+\s*[a-z]")  # "2 coca cola" on its own is a request too


def parse_request_rules(text: str, watchlist: list[dict]) -> list[dict]:
    """Rule-based request parser for --no-llm runs: 'also add 6 more eggs, 2 bread and 1 litre milk'.
    Only fires when the message contains an ordering verb, so 'thanks, looks good' adds nothing."""
    text = (text or "").lower()
    if not _INTENT.search(text):
        return []
    items = []
    for part in re.split(r",|\band\b|\n|;|\+", text):
        part = re.sub(r"\b(also|add|order|please|pls|buy|get|needs?|needed|want|wanted|bring|require[sd]?|send|is|are|"
                      r"i|we|some|me|us|of|more|extra|plus)\b", " ", part)
        size = ""
        m = _SIZE.search(part)
        if m:
            size = f"{m.group(1)} {m.group(2)}"
            part = part[: m.start()] + part[m.end():]
        is_packs = bool(re.search(r"\bpacks?\b|\bpackets?\b", part))
        part = re.sub(r"\bpacks?\b|\bpackets?\b|\bx\b", " ", part)
        part = re.sub(r"\s+", " ", part).strip(" .!?")
        if not part:
            continue
        m = re.match(r"(\d+)\s+(.+)", part)
        qty, name = (int(m.group(1)), m.group(2).strip()) if m else (1, part)
        if not name or name.isdigit():
            continue
        hit = find_list_item(name, watchlist)
        if hit:  # "6 more eggs" -> 6 individual eggs; "2 packs of coca cola" -> 2 packs
            items.append({"name": hit["name"], "quantity": qty, "count_type": "packs" if is_packs else "units",
                          "size": "", "search_query": hit["search_query"]})
        else:
            items.append({"name": name, "quantity": qty, "count_type": "packs", "size": size, "search_query": name})
    return items


def merge_request(needs: dict, watchlist: list[dict], req: dict) -> dict:
    """Add a user request to the needs (keyed by item id). List items add on top of any shortage."""
    qty = max(1, min(60, int(req.get("quantity") or 1)))
    hit = find_list_item(req["name"], watchlist)
    if hit:
        units = qty if req.get("count_type") == "units" else qty * hit["units_per_pack"]
        need = needs.get(hit["id"])
        if need:
            need["need_units"] += units
            need["requested"] = True
        else:
            need = needs[hit["id"]] = {"item": hit, "detected": None, "need_units": units, "extra": False,
                                       "requested": True, "status": "pending"}
        return need
    item_id = "extra-" + slug(req["name"])
    by_units = req.get("count_type") == "units"  # '2 green apples' = 2 apples (packs computed from the size)
    need = needs.get(item_id)
    if need:
        if need.get("by_units") == by_units:
            need["need_units"] += qty
        return need
    item = {"id": item_id, "name": req["name"].strip(), "search_query": (req.get("search_query") or req["name"]).strip(),
            "match": "", "exclude": "", "size": (req.get("size") or "").strip(), "units_per_pack": 1,
            "target": qty, "threshold": 0}
    need = needs[item_id] = {"item": item, "detected": None, "need_units": qty, "extra": True, "by_units": by_units,
                             "status": "pending"}
    return need
