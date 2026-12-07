"""Model token usage aggregation and optional cost estimation (Week 2 Day 4).

Rules:
- Only token counts the gateway reported are used. A call without usage is counted as "unavailable",
  never as zero.
- Totals are "complete" only when every model call reported usage; otherwise "partial" (sums over the
  calls that reported) or "unavailable".
- Cost is estimated only when usage is complete AND pricing is configured for exactly this model id
  (MODEL_PRICING_MODEL == OPENAI_MODEL, input and output prices set). Nothing is inferred from the
  model name: FundLens uses the subAPI alias "claude", which does not identify a Claude model or a
  pricing tier, and subAPI usage is not necessarily what any provider bills.
- An estimate is always labelled "estimate" with the configured pricing source.
"""

from dataclasses import dataclass

TOKEN_FIELDS = (("input_tokens", "prompt_tokens"), ("output_tokens", "completion_tokens"),
                ("total_tokens", "total_tokens"))


@dataclass(frozen=True)
class Pricing:
    model: str
    input_per_mtok: float
    output_per_mtok: float
    currency: str = "USD"
    source: str = ""


def pricing_from_settings(settings) -> Pricing | None:
    model = getattr(settings, "model_pricing_model", "") or ""
    pin = getattr(settings, "model_price_input_per_mtok", None)
    pout = getattr(settings, "model_price_output_per_mtok", None)
    if not model or pin is None or pout is None:
        return None
    return Pricing(model=model, input_per_mtok=float(pin), output_per_mtok=float(pout),
                   currency=getattr(settings, "model_price_currency", "USD") or "USD",
                   source=getattr(settings, "model_pricing_source", "") or "configured (no source given)")


def _reported(usage) -> dict | None:
    """Token fields the gateway actually reported (non-negative ints), or None."""
    if not isinstance(usage, dict):
        return None
    out = {}
    for name, key in TOKEN_FIELDS:
        value = usage.get(key, usage.get(name))
        if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
            out[name] = value
    return out or None


def run_spend(usages: list, model: str, pricing: Pricing | None) -> tuple[int, float | None]:
    """(reported input+output tokens so far, estimated cost so far or None). Calls without usage add 0,
    so the token figure is a lower bound of real usage, never an invented one."""
    reported = [r for r in (_reported(u) for u in usages) if r]
    tokens = sum(r.get("input_tokens", 0) + r.get("output_tokens", 0) for r in reported)
    cost = None
    if pricing is not None and pricing.model == model:
        cost = sum(r.get("input_tokens", 0) * pricing.input_per_mtok + r.get("output_tokens", 0) * pricing.output_per_mtok
                   for r in reported) / 1e6
    return tokens, cost


def aggregate_usage(usages: list, model: str, response_models: list[str] | None = None,
                    pricing: Pricing | None = None) -> dict:
    """Summarise per-call usage dicts (None or "unavailable" for calls without usage)."""
    calls = len(usages)
    reported = [r for r in (_reported(u) for u in usages) if r is not None]
    totals = {}
    for name, _ in TOKEN_FIELDS:
        values = [r[name] for r in reported if name in r]
        # a field is summed only when every reporting call has it
        totals[name] = sum(values) if reported and len(values) == len(reported) else None
    if calls and len(reported) == calls:
        status = "complete"
    elif reported:
        status = "partial"
    else:
        status = "unavailable"
    summary = {
        "model": model,
        "response_models": sorted({m for m in (response_models or []) if m}) or None,
        "model_calls": calls,
        "calls_with_usage": len(reported),
        "usage_status": status,
        "input_tokens": totals["input_tokens"],
        "output_tokens": totals["output_tokens"],
        "total_tokens": totals["total_tokens"],
        "source": "token counts as reported by the model gateway (subAPI); not verified against billing",
    }
    summary["cost"] = estimate_cost(summary, model, pricing)
    if summary["cost"]["status"] == "estimate":  # per model call, only when the run total is an estimate
        summary["cost"]["per_call"] = [
            {"call": index + 1, "input_tokens": r["input_tokens"], "output_tokens": r["output_tokens"],
             "estimated_cost": round((r["input_tokens"] * pricing.input_per_mtok
                                      + r["output_tokens"] * pricing.output_per_mtok) / 1e6, 6)}
            for index, r in enumerate(_reported(u) for u in usages)]
    return summary


def estimate_cost(summary: dict, model: str, pricing: Pricing | None) -> dict:
    if pricing is None:
        return {"status": "unavailable", "reason": "pricing_not_configured", "estimated_cost": None}
    if pricing.model != model:
        return {"status": "unavailable", "reason": "pricing_model_mismatch", "estimated_cost": None,
                "pricing_model": pricing.model}
    if summary["usage_status"] != "complete":
        return {"status": "unavailable", "reason": f"usage_{summary['usage_status']}", "estimated_cost": None}
    if summary["input_tokens"] is None or summary["output_tokens"] is None:
        return {"status": "unavailable", "reason": "input_or_output_tokens_not_reported", "estimated_cost": None}
    cost = (summary["input_tokens"] * pricing.input_per_mtok + summary["output_tokens"] * pricing.output_per_mtok) / 1e6
    return {
        "status": "estimate",
        "estimated_cost": round(cost, 6),
        "currency": pricing.currency,
        "pricing_source": pricing.source,
        "pricing_model": pricing.model,
        "input_price_per_mtok": pricing.input_per_mtok,
        "output_price_per_mtok": pricing.output_per_mtok,
        "note": "Estimate from reported tokens and configured prices; not a bill.",
    }
