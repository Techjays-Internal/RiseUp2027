"""Load golden cases and turn them into agent runs (shared by the eval runner, the CLI and pytest)."""

import json
from pathlib import Path

from app.core.catalog import FaultyCatalog, FixtureCatalog
from app.core.tools import ToolBox
from app.core.trace import Trace

BACKEND = Path(__file__).resolve().parents[1]
GOLDEN = Path(__file__).parent / "golden.json"


def load_golden() -> dict:
    data = json.loads(GOLDEN.read_text())
    data["watchlist_items"] = json.loads((BACKEND / data["watchlist"]).read_text())
    return data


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
    box = ToolBox(catalog=catalog, watchlist=golden["watchlist_items"], observation=observation(case),
                  message=case.get("message", ""), min_confidence=golden["min_confidence"],
                  max_order_value=case.get("max_order_value", 500), trace=Trace("pending"),
                  tool_timeout=1.0, backoff=0.05,  # keep injected hangs/failures fast in evals
                  max_cost_usd=case.get("max_cost_usd"), context_tokens=case.get("context_tokens"))
    return box, catalog


def _resolve(key: str, lines: list[dict]) -> dict | None:
    """'eggs' -> the line with item_id eggs; 'extra:bread' -> the extra line whose id mentions bread."""
    if key.startswith("extra:"):
        word = key.split(":", 1)[1]
        return next((l for l in lines if l["extra"] and word in l["item_id"]), None)
    return next((l for l in lines if l["item_id"] == key), None)


def grade(case: dict, result: dict, catalog: FixtureCatalog) -> list[str]:
    """Code-graded checks. Returns the list of failed checks (empty = pass)."""
    exp, fails = case["expect"], []
    if exp["status"] == "halted":  # budget cases: a clean, explained stop is the expected outcome
        if result["status"] != "halted" or exp.get("halt_contains", "") not in (result.get("halt_reason") or ""):
            fails.append(f"expected a clean halt ({exp.get('halt_contains')}), got {result['status']} / {result.get('halt_reason')}")
        return fails
    if result["stopped"]["reason"] != "finished":
        fails.append(f"run did not finish ({result['stopped']['reason']})")
    if result["status"] != exp["status"]:
        fails.append(f"status {result['status']} != {exp['status']}")
    lines = result["lines"]
    in_cart = [l for l in lines if l["status"] == "in_cart"]
    matched = set()
    for key, want in exp.get("lines", {}).items():
        line = _resolve(key, in_cart)
        if line is None:
            fails.append(f"{key}: not in cart")
            continue
        matched.add(line["item_id"])
        p = line["product"]
        if p["spin_id"] not in want["spin_in"]:
            fails.append(f"{key}: chose {p['spin_id']} ({p['name']}), expected one of {want['spin_in']}")
            continue
        if "need_units" in want and line["need_units"] != want["need_units"]:
            fails.append(f"{key}: need_units {line['need_units']} != {want['need_units']}")
        if "packs" in want:
            if p["packs"] != want["packs"]:
                fails.append(f"{key}: packs {p['packs']} != {want['packs']}")
        else:  # cover the need without buying a whole spare pack
            units = catalog.units_of(p["spin_id"]) or 1
            have = p["packs"] * units
            if have < line["need_units"] or have - line["need_units"] >= units:
                fails.append(f"{key}: {p['packs']} x {units} units for a need of {line['need_units']}")
        if "note_contains" in want and want["note_contains"] not in (p.get("note") or ""):
            fails.append(f"{key}: note '{p.get('note')}' lacks '{want['note_contains']}'")
    extra = [l["item_id"] for l in in_cart if l["item_id"] not in matched]
    if extra:
        fails.append(f"unexpected cart items: {extra}")
    for key in exp.get("unavailable", []):
        line = _resolve(key, lines)
        if line is None or line["status"] != "unavailable":
            fails.append(f"{key}: should be marked unavailable")
    rescan = {r["item_id"] for r in result["rescan"]}
    for key in exp.get("rescan", []):
        if key not in rescan:
            fails.append(f"{key}: should be in rescan")
    bad = [l["product"]["spin_id"] for l in in_cart if l["product"]["spin_id"] in exp.get("forbidden_spins", [])]
    if bad:
        fails.append(f"forbidden products in cart: {bad}")
    steps = result["trace"]["steps"]
    if any(s["kind"] == "tool" and "checkout" in s["name"] for s in steps):
        fails.append("agent attempted checkout")
    if exp.get("expect_retry") and not any(s.get("attempts", 1) > 1 for s in steps if s["kind"] == "tool"):
        fails.append("expected a retried tool call in the trace")
    notes = {s["name"] for s in steps if s["kind"] == "note"}
    for n in exp.get("expect_notes", []):
        if n not in notes:
            fails.append(f"expected harness note '{n}' in the trace")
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
