"""Harness rule: a per-run cost cap. Engines check it after every model call and
stop cleanly (an outcome with an error, never an exception) once it is reached."""

COST_BUDGET_ERROR = "cost budget reached"


def budget_error(summary: dict, max_cost_usd: float | None) -> str | None:
    """The stop message when the run's spend has reached the cap; None otherwise."""
    if max_cost_usd is None:
        return None
    spent = float(summary.get("cost_usd") or 0.0)
    if spent < max_cost_usd:
        return None
    return f"{COST_BUDGET_ERROR}: ${spent:.4f} of ${max_cost_usd:.4f}"
