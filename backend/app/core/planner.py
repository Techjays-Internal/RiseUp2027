"""Entry point for one restock run: plan(box, engine) -> cart proposal + trace.

Engines:
  pydantic-ai  LLM through Pydantic AI (production default)
  raw          LLM through the hand-written loop (raw_loop.py)
  rules        no LLM: the hand-written loop driven by RulePolicy (CLI --no-llm, evals, LLM-down fallback)
"""

from .. import config, vision
from .policies import OpenAIToolPolicy, RulePolicy
from .pydantic_engine import run_pydantic
from .raw_loop import run_raw
from .tools import ToolBox

ENGINES = ("pydantic-ai", "raw", "rules")


def llm_available() -> bool:
    return bool(config.LLM_API_KEY)


async def plan(box: ToolBox, engine: str = "pydantic-ai", *, max_steps: int | None = None) -> dict:
    max_steps = max_steps or config.AGENT_MAX_STEPS
    if engine not in ENGINES:
        raise ValueError(f"engine must be one of {ENGINES}")
    box.trace.engine = engine if engine == "rules" else f"{engine} · {config.LLM_MODEL}"
    if engine == "rules":
        stop = await run_raw(box, RulePolicy(box.message, box.watchlist), max_steps=max_steps)
    elif engine == "raw":
        stop = await run_raw(box, OpenAIToolPolicy(vision.get_client(), config.LLM_MODEL), max_steps=max_steps)
    else:
        stop = await run_pydantic(box, vision._get_model(), max_steps=max_steps)
    result = box.result()
    result["engine"] = engine
    result["stopped"] = stop
    result["trace"] = box.trace.to_dict()
    log_run(result)
    return result


def log_run(result: dict) -> None:
    """Every run is appended to data/agent_runs.jsonl (engine, status, steps, tokens, cost, latency)."""
    import json
    from datetime import datetime, timezone
    try:
        t = result["trace"]["totals"]
        row = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "engine": result["trace"]["engine"],
               "status": result["status"], "stopped": result["stopped"]["reason"], **t}
        with open(config.DATA_DIR / "agent_runs.jsonl", "a") as f:
            f.write(json.dumps(row) + "\n")
    except OSError:
        pass


SETTING_TO_ENGINE = {"llm": "pydantic-ai", "raw": "raw", "rules": "rules"}


def _to_order_lines(lines: list[dict], result: dict) -> tuple[list[dict], list[dict]]:
    """Map the agent's decisions back onto the server's order lines + Swiggy update_cart entries."""
    by_id = {l["item_id"]: l for l in result["lines"]}
    by = "rules" if result["engine"] == "rules" else "llm"
    out, cart = [], []
    for line in lines:
        dec = by_id.get(line["item"]["id"]) or {"status": "pending"}
        if dec["status"] == "in_cart":
            p = dec["product"]
            out.append(line | {"status": "ok", "packs": p["packs"], "note": p["note"], "product": {
                "name": p["name"], "size": p["size"], "spin_id": p["spin_id"], "sku_id": p["sku_id"],
                "unit_price": p["unit_price"], "image_url": p.get("image_url"), "max_quantity": p["max_quantity"],
                "units_in_pack": p["units_in_pack"], "selection": {"by": by, "reason": p["reason"]}}})
            entry = {"spinId": p["spin_id"], "quantity": p["packs"]}
            if p.get("sku_id"):
                entry["skuId"] = p["sku_id"]
            cart.append(entry)
        else:
            note = dec.get("note") or "the agent did not decide on this item"
            out.append(line | {"status": "unavailable", "packs": 0, "product": None, "note": note})
    return out, cart


async def plan_for_order(lines: list[dict], catalog, settings: dict, log=None) -> tuple[list[dict], list[dict], dict]:
    """Server path: the inventory engine already confirmed `lines`; the agent picks products for them.
    Falls back to the rule policy if the LLM engine errors or does not finish."""
    engine = SETTING_TO_ENGINE.get(settings.get("product_selection", "llm"), "pydantic-ai")
    if engine != "rules" and not llm_available():
        engine = "rules"
    result = None
    if engine != "rules":
        try:
            result = await plan(ToolBox(catalog=catalog, needs=lines, max_order_value=settings["max_order_value"],
                                        priority=settings.get("product_priority")), engine)
            if result["status"] in ("incomplete", "halted"):
                raise RuntimeError(result["stopped"]["reason"])
        except Exception as e:  # noqa: BLE001 - never let an LLM problem block a restock
            if log:
                log("warn", "agent", f"{engine} agent failed ({type(e).__name__}: {str(e)[:160]}) - using the rule policy")
            result = None
    if result is None:
        result = await plan(ToolBox(catalog=catalog, needs=lines, max_order_value=settings["max_order_value"],
                                    priority=settings.get("product_priority")), "rules")
    out, cart = _to_order_lines(lines, result)
    agent_info = {"engine": result["engine"], "status": result["status"], "summary": result["summary"],
                  "trace": result["trace"]}
    return out, cart, agent_info
