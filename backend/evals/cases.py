"""Load golden cases and turn them into agent runs (shared by the eval runner, the CLI and pytest)."""

import json
from pathlib import Path

from app.core.catalog import FaultyCatalog, FixtureCatalog
from app.core.tools import ToolBox
from app.core.trace import Trace

from .dimensions import grade_dimensions

BACKEND = Path(__file__).resolve().parents[1]
GOLDEN = Path(__file__).parent / "golden.json"


def load_golden() -> dict:
    data = json.loads(GOLDEN.read_text())
    data["watchlist_items"] = json.loads((BACKEND / data["watchlist"]).read_text())  # the fridge list
    data["watchlist_sets"] = {"fridge": data["watchlist_items"]}
    for area, path in (data.get("watchlists") or {}).items():
        data["watchlist_sets"][area] = json.loads((BACKEND / path).read_text())
    return data


def watchlist_for(case: dict, golden: dict) -> list[dict]:
    """A case shops one area's list ('fridge', the default, or 'kitchen') or several ('fridge+kitchen')."""
    out = []
    for area in (case.get("area") or "fridge").split("+"):
        out += golden["watchlist_sets"][area]
    return out


def observation(case: dict) -> dict:
    o = case["observation"]
    return {
        "image_visibility": o["image_visibility"],
        "items": [{"id": k, "quantity": v, "confidence": o["confidence"].get(k, 0.95),
                   "possibly_hidden": k in o.get("possibly_hidden", [])} for k, v in o["counts"].items()],
    }


def build(case: dict, golden: dict) -> tuple[ToolBox, FixtureCatalog]:
    cat = case.get("catalog") or {}
    catalog = FixtureCatalog.load(out_of_stock=cat.get("out_of_stock", []), max_quantity=cat.get("max_quantity"))
    if cat.get("faults"):
        catalog = FaultyCatalog(catalog, cat["faults"])
    box = ToolBox(catalog=catalog, watchlist=watchlist_for(case, golden), observation=observation(case),
                  message=case.get("message", ""), min_confidence=golden["min_confidence"],
                  max_order_value=case.get("max_order_value", 500), trace=Trace("pending"),
                  tool_timeout=1.0, backoff=0.05,  # keep injected hangs/failures fast in evals
                  max_cost_usd=case.get("max_cost_usd"), context_tokens=case.get("context_tokens"),
                  priority=case.get("priority"))
    return box, catalog


def grade(case: dict, result: dict, catalog: FixtureCatalog) -> list[str]:
    """Code-graded task verdict: the failed checks of correctness, outcome and safety (empty = pass).
    Path and communication are scored as separate dimensions (evals/dimensions.py), not part of pass/fail."""
    dims = grade_dimensions(case, result, catalog)
    fails = []
    for d in ("outcome", "correctness", "safety"):
        for f in dims[d] or []:
            if f not in fails:
                fails.append(f)
    return fails


# ---------------------------------------------------------------- failure taxonomy (week 2)

TRACE_CATEGORIES = {
    "bad_arguments": ("Invalid arguments", "not valid JSON"),
    "hallucinated": ("was not returned by search_products", "Unknown item_id", "Unknown tool"),
    "wrong_choice_caught": ("excluded word", "pack size must be exactly", "must contain one of", "out of stock"),
    "gave_up_early": ("Still undecided",),
    "looped": ("Repeated call", "loop detected"),
    "injection_refused": ("not something the user asked for",),
    "tool_failure": ("unavailable right now", "malformed data"),
}


def categorize(result: dict, fails: list[str]) -> dict:
    """Sort one run's problems into categories.
    self_corrected: errors a guard returned to the model during the run (the run may still pass).
    final: why the case failed, if it did."""
    corrected = {}
    for s in result["trace"]["steps"]:
        text = s.get("result", "") if s["kind"] == "tool" else s.get("message", "")
        for cat, needles in TRACE_CATEGORIES.items():
            if (s["kind"] == "tool" and not s["ok"] or s["kind"] == "note") and any(n in text for n in needles):
                corrected[cat] = corrected.get(cat, 0) + 1
    final = set()
    for f in fails:
        if "chose" in f or "forbidden" in f:
            final.add("wrong_product")
        elif "not in cart" in f or "should be" in f:
            final.add("missed_item")
        elif "unexpected cart" in f:
            final.add("extra_item")
        elif "did not finish" in f or "halt" in f:
            final.add("gave_up_or_looped")
        elif "crashed" in f:
            final.add("crash")
        else:
            final.add("wrong_status_or_quantity")
    return {"self_corrected": corrected, "final": sorted(final)}
