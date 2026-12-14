"""Per-run cost cap: checked before every model call by both agent loops."""

from support_resolver.trace.tracer import Tracer


def over_budget(tracer: Tracer, max_cost_usd: float) -> bool:
    """True once the run's spend reaches the cap.

    When the model has no list price the cost is unknown, so the cap cannot apply; that is
    recorded once per run as a cost_cap_unavailable event and the run continues.
    """
    spent = tracer.totals()["cost_usd"]
    if spent is None:
        if "cost_cap_unavailable" not in tracer.flags:
            tracer.flags.add("cost_cap_unavailable")
            tracer.event("cost_cap_unavailable", model=tracer.model, cap_usd=max_cost_usd)
        return False
    return spent >= max_cost_usd
