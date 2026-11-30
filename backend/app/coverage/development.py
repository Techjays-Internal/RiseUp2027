"""The swap-vs-train recommendation agent — LangGraph, same resilience
pattern as the Coverage Agent (graph.py): deterministic context gathering →
one bounded LLM call → validate → retry-or-fallback → decide → report.

This is agent #2 of the roadmap in ../../../tooling-strategy.md, and it's
deliberately a richer branch set than the Coverage Agent's recommend/hold:
for a weak SO×product pairing (product_fit.py's "poor" band), the decision
is one of **swap / train / both / hold** — not a binary — which is exactly
the case tooling-strategy.md made for why LangGraph gets more valuable as
more agents get built, not less.

    START -> load_context -> (no history at all?) -> hold -> report -> END
                           -> advise -> (invalid, retries<2) -> advise (cycle)
                                     -> (valid) -> decide -> report -> END
                                     -> (invalid, retries>=2) -> fallback -> decide
"""

import json
from datetime import date, timedelta
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from .llm import get_client
from .product_fit import ProductFitRow

MAX_RETRIES = 2
CONFIDENCE_THRESHOLD = 0.55
RECENT_HISTORY_DAYS = 180

SYSTEM_PROMPT = """You are the field-force development advisor for an FMCG/\
pharma distribution platform. A Sales Officer has a weak sell-through rate \
on one product over the last 90 days. You're given: their sell-through \
evidence for this product, their most recent training and assessment \
history on it, their sell-through on their OTHER certified products (to see \
if they're strong elsewhere), and their day/time performance pattern (which \
day and time slot they sell best on).

Decide exactly one of:
- "swap_and_test": reassign them to a clearly stronger product AND monitor \
the result — they're plainly better suited elsewhere and a swap target exists.
- "keep_and_test": keep them on THIS product for a few more days and keep \
measuring — the dip may be temporary, they show aptitude (decent assessment), \
or their day/time pattern suggests scheduling, not ability, is the problem.
- "train": keep them on this product but assign training first — aptitude is \
there but knowledge gaps show in the assessment.
- "both": swap them off now AND flag training so they could return later.
- "hold": evidence too thin/ambiguous — park for manager review.

Use the day/time pattern: if they have a clear strong day/slot, lean toward \
keep_and_test (reschedule, don't reassign). Ground your rationale only in the \
evidence. If recommending swap_and_test or both and a clearly stronger other \
product exists, name it as swap_target_sku; otherwise null.

Respond with ONLY a JSON object of this exact shape:
{"decision": "keep_and_test", "confidence": 0.82, "rationale": "...", "swap_target_sku": null}
"""


class DevelopmentState(TypedDict, total=False):
    conn: object
    so_id: str
    sku: str
    pairing: ProductFitRow
    other_pairings: list[ProductFitRow]
    recent_training: dict | None
    recent_assessment: dict | None
    daytime: dict | None
    messages: list[dict]
    retry_count: int
    validation_error: str | None
    parsed: dict | None
    used_fallback: bool
    decision: str  # swap | train | both | hold
    confidence: float | None
    rationale: str
    swap_target_sku: str | None
    hold_reason: str | None
    report: dict


def _load_recent(conn, so_id: str, sku: str, reference_date: date) -> tuple[dict | None, dict | None]:
    cutoff = (reference_date - timedelta(days=RECENT_HISTORY_DAYS)).isoformat()
    training = conn.execute(
        "SELECT * FROM so_training_sessions WHERE so_id = ? AND sku = ? AND completed_on >= ? "
        "ORDER BY completed_on DESC LIMIT 1",
        (so_id, sku, cutoff),
    ).fetchone()
    assessment = conn.execute(
        "SELECT * FROM so_assessments WHERE so_id = ? AND sku = ? AND taken_on >= ? "
        "ORDER BY taken_on DESC LIMIT 1",
        (so_id, sku, cutoff),
    ).fetchone()
    return (dict(training) if training else None, dict(assessment) if assessment else None)


def load_context(state: DevelopmentState) -> DevelopmentState:
    from .product_fit import compute_product_fit
    from .seed import REFERENCE_DATE

    from .daytime import daytime_summary_for_prompt

    conn = state["conn"]
    all_rows = compute_product_fit(conn, REFERENCE_DATE)
    pairing = next((r for r in all_rows if r.so_id == state["so_id"] and r.sku == state["sku"]), None)
    other = [r for r in all_rows if r.so_id == state["so_id"] and r.sku != state["sku"]]
    training, assessment = _load_recent(conn, state["so_id"], state["sku"], REFERENCE_DATE)
    daytime = daytime_summary_for_prompt(conn, state["so_id"], REFERENCE_DATE)

    return {
        **state,
        "pairing": pairing,
        "other_pairings": other,
        "recent_training": training,
        "recent_assessment": assessment,
        "daytime": daytime,
        "retry_count": 0,
        "parsed": None,
        "validation_error": None,
        "used_fallback": False,
    }


def route_after_load(state: DevelopmentState) -> str:
    if state["pairing"] is None or state["pairing"].report_count < 3:
        return "hold"
    return "advise"


def _build_prompt(state: DevelopmentState) -> str:
    pairing = state["pairing"]
    payload = {
        "so_id": state["so_id"],
        "weak_product": {
            "sku": pairing.sku,
            "product_name": pairing.product_name,
            "sell_through_rate": pairing.sell_through_rate,
            "units_given": pairing.units_given,
            "units_sold": pairing.units_sold,
            "report_count": pairing.report_count,
        },
        "other_certified_products": [
            {"sku": r.sku, "product_name": r.product_name, "sell_through_rate": r.sell_through_rate, "band": r.band}
            for r in state["other_pairings"]
        ],
        "recent_training": state["recent_training"],
        "recent_assessment": state["recent_assessment"],
        "daytime_pattern": state.get("daytime"),
    }
    return json.dumps(payload, indent=2)


VALID_DECISIONS = ("swap_and_test", "keep_and_test", "train", "both", "hold")


def _validate(parsed: dict, candidate_skus: set[str]) -> dict:
    if "decision" not in parsed or parsed["decision"] not in VALID_DECISIONS:
        raise ValueError(f"decision must be one of {VALID_DECISIONS}")
    if "confidence" not in parsed or not isinstance(parsed["confidence"], (int, float)) or not (0 <= parsed["confidence"] <= 1):
        raise ValueError("confidence must be a number in [0, 1]")
    if "rationale" not in parsed or not isinstance(parsed["rationale"], str):
        raise ValueError("rationale must be a string")
    target = parsed.get("swap_target_sku")
    if target is not None and target not in candidate_skus:
        raise ValueError(f"swap_target_sku {target!r} is not one of this SO's other certified products")
    return parsed


def advise(state: DevelopmentState) -> DevelopmentState:
    messages = state.get("messages")
    if messages is None:
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": _build_prompt(state)},
        ]
    else:
        messages = [
            *messages,
            {
                "role": "user",
                "content": f"Your previous response was invalid: {state['validation_error']}. "
                "Reply again with ONLY the corrected JSON object, same shape.",
            },
        ]

    candidate_skus = {r.sku for r in state["other_pairings"]}
    try:
        completion = get_client().chat.completions.create(
            model=settings.gemini_model,
            response_format={"type": "json_object"},
            messages=messages,
        )
        raw = completion.choices[0].message.content or "{}"
        parsed = _validate(json.loads(raw), candidate_skus)
        return {**state, "messages": [*messages, {"role": "assistant", "content": raw}], "parsed": parsed, "validation_error": None}
    except Exception as exc:
        return {**state, "messages": messages, "parsed": None, "validation_error": str(exc), "retry_count": state["retry_count"] + 1}


def route_after_advise(state: DevelopmentState) -> str:
    if state["parsed"] is not None:
        return "decide"
    if state["retry_count"] > MAX_RETRIES:
        return "fallback"
    return "advise"


def fallback(state: DevelopmentState) -> DevelopmentState:
    """Deterministic rule, used only if the LLM is unreachable/invalid after
    retries — mirrors graph.py's fallback philosophy: never hard-fail."""
    good_elsewhere = [r for r in state["other_pairings"] if r.band == "good"]
    assessment = state["recent_assessment"]
    shows_aptitude = assessment is not None and assessment["score"] >= 70
    daytime = state.get("daytime") or {}
    has_strong_day = daytime.get("best_day") is not None

    if good_elsewhere:
        best = max(good_elsewhere, key=lambda r: r.sell_through_rate)
        decision, target = ("both" if shows_aptitude else "swap_and_test"), best.sku
        rationale = (
            f"Deterministic fallback: {state['pairing'].sell_through_rate:.0%} sell-through on "
            f"{state['pairing'].product_name} vs {best.sell_through_rate:.0%} on {best.product_name} — "
            "a clear fit elsewhere; reassign and keep measuring."
        )
    elif shows_aptitude and has_strong_day:
        decision, target = "keep_and_test", None
        rationale = (
            f"Deterministic fallback: assessment {assessment['score']:.0f}/100 shows aptitude and "
            f"they sell best on {daytime['best_day']} ({daytime.get('best_slot') or 'n/a'}) — "
            "the dip looks like scheduling, not ability. Keep them on it a few more days and re-measure."
        )
    elif shows_aptitude:
        decision, target = "train", None
        rationale = (
            f"Deterministic fallback: recent assessment score {assessment['score']:.0f}/100 shows "
            "aptitude despite weak execution — invest in training before reassigning."
        )
    else:
        decision, target = "hold", None
        rationale = "Deterministic fallback: no stronger alternative product and no recent assessment evidence of aptitude — needs manager review."

    parsed = {"decision": decision, "confidence": 0.6, "rationale": rationale, "swap_target_sku": target}
    return {**state, "parsed": parsed, "used_fallback": True}


def decide(state: DevelopmentState) -> DevelopmentState:
    parsed = state["parsed"]
    confidence = float(parsed["confidence"])
    if confidence < CONFIDENCE_THRESHOLD:
        return {
            **state,
            "decision": "hold",
            "confidence": confidence,
            "rationale": parsed["rationale"],
            "swap_target_sku": None,
            "hold_reason": f"Advisor confidence {confidence:.2f} is below the {CONFIDENCE_THRESHOLD:.2f} threshold.",
        }
    return {
        **state,
        "decision": parsed["decision"],
        "confidence": confidence,
        "rationale": parsed["rationale"],
        "swap_target_sku": parsed.get("swap_target_sku"),
        "hold_reason": "Advisor recommended hold." if parsed["decision"] == "hold" else None,
    }


def hold_no_data(state: DevelopmentState) -> DevelopmentState:
    report_count = state["pairing"].report_count if state["pairing"] else 0
    return {
        **state,
        "decision": "hold",
        "confidence": None,
        "rationale": "Not enough field data (fewer than 3 DCR entries) to make a development recommendation.",
        "swap_target_sku": None,
        "hold_reason": "insufficient_data",
        "used_fallback": False,
    }


def report(state: DevelopmentState) -> DevelopmentState:
    pairing = state.get("pairing")
    rep = {
        "so_id": state["so_id"],
        "sku": state["sku"],
        "product_name": pairing.product_name if pairing else state["sku"],
        "sell_through_rate": pairing.sell_through_rate if pairing else None,
        "decision": state["decision"],
        "confidence": state.get("confidence"),
        "rationale": state["rationale"],
        "swap_target_sku": state.get("swap_target_sku"),
        "hold_reason": state.get("hold_reason"),
        "used_fallback": state.get("used_fallback", False),
    }
    return {**state, "report": rep}


def build_graph():
    graph = StateGraph(DevelopmentState)
    graph.add_node("load_context", load_context)
    graph.add_node("advise", advise)
    graph.add_node("fallback", fallback)
    graph.add_node("decide", decide)
    graph.add_node("hold", hold_no_data)
    graph.add_node("report", report)

    graph.add_edge(START, "load_context")
    graph.add_conditional_edges("load_context", route_after_load, {"advise": "advise", "hold": "hold"})
    graph.add_conditional_edges("advise", route_after_advise, {"advise": "advise", "decide": "decide", "fallback": "fallback"})
    graph.add_edge("fallback", "decide")
    graph.add_edge("decide", "report")
    graph.add_edge("hold", "report")
    graph.add_edge("report", END)
    return graph.compile()


def run_development_agent(conn, so_id: str, sku: str) -> dict:
    app = build_graph()
    final_state = app.invoke({"conn": conn, "so_id": so_id, "sku": sku}, config={"recursion_limit": 50})
    return final_state["report"]
