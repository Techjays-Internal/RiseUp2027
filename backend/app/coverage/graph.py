"""The Coverage Agent — a LangGraph state machine, not a flat loop.

Why LangGraph here (see PRD.md §5 for the full rejected-alternatives story):
this flow needs a genuine HOLD state (park an ambiguous absence event for a
manager instead of forcing a guess) and a genuine RETRY cycle (bad/unparseable
LLM output loops back into the same rank node with the error appended, up to
two more attempts, before falling back to the deterministic shortlist order).
Both are first-class graph structure here, not something bolted onto a
single function call.

    load_context ─▶ (no candidates?) ──────────────────────▶ decide
          │                                                     ▲
          ▼ (has candidates)                                    │
         rank ──▶ (invalid, retries < 2) ──▶ rank (cycle)        │
          │                                                     │
          └─▶ (valid) ─────────────────────────────────────────▶ decide
          └─▶ (invalid, retries >= 2) ──▶ fallback ─────────────▶ decide
                                                                   │
                                                                   ▼
                                                                 report
                                                                   │
                                        (recommend) ──▶ notify ──▶ END
                                        (hold) ─────────────────▶ END
"""

import json
from datetime import datetime, timezone
from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph

from .llm import SYSTEM_PROMPT, build_user_prompt, call_ranker, validate_ranking
from .models import AbsenceEvent, Candidate, Territory
from .notify import notify_manager
from .report import build_report, save_assignment
from .shortlist import build_shortlist

MAX_RETRIES = 2
HOLD_CONFIDENCE_THRESHOLD = 0.55


class CoverageState(TypedDict, total=False):
    conn: object  # sqlite3.Connection — not serialized, in-process only
    event_id: str
    event: AbsenceEvent
    territory: Territory
    candidates: list[Candidate]
    candidate_by_id: dict[str, Candidate]
    messages: list[dict]
    retry_count: int
    validation_error: str | None
    ranking: list[dict] | None
    used_fallback: bool
    decision: Literal["recommend", "hold"]
    assigned_so_id: str | None
    confidence: float | None
    rationale: str
    hold_reason: str | None
    report: dict


def load_context(state: CoverageState) -> CoverageState:
    event, territory, candidates = build_shortlist(state["conn"], state["event_id"])
    return {
        **state,
        "event": event,
        "territory": territory,
        "candidates": candidates,
        "candidate_by_id": {c.so_id: c for c in candidates},
        "retry_count": 0,
        "ranking": None,
        "validation_error": None,
        "used_fallback": False,
    }


def route_after_load(state: CoverageState) -> str:
    return "rank" if state["candidates"] else "decide"


def rank(state: CoverageState) -> CoverageState:
    messages = state.get("messages")
    if messages is None:
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": build_user_prompt(
                    state["event"], state["territory"], state["candidates"]
                ),
            },
        ]
    else:
        messages = [
            *messages,
            {
                "role": "user",
                "content": (
                    f"Your previous response was invalid: {state['validation_error']}. "
                    "Reply again with ONLY the corrected JSON object, same shape."
                ),
            },
        ]

    candidate_ids = set(state["candidate_by_id"])
    try:
        raw_text = call_ranker(messages)
        parsed = json.loads(raw_text)
        ranking = validate_ranking(parsed, candidate_ids)
        return {
            **state,
            "messages": [*messages, {"role": "assistant", "content": raw_text}],
            "ranking": ranking,
            "validation_error": None,
        }
    except Exception as exc:  # malformed JSON, schema mismatch, or API/network error
        return {
            **state,
            "messages": messages,
            "ranking": None,
            "validation_error": str(exc),
            "retry_count": state["retry_count"] + 1,
        }


def route_after_rank(state: CoverageState) -> str:
    if state["ranking"] is not None:
        return "decide"
    if state["retry_count"] > MAX_RETRIES:
        return "fallback"
    return "rank"


def fallback(state: CoverageState) -> CoverageState:
    # Deterministic order (shortlist.py already sorted candidates best-first).
    ranking = [
        {
            "so_id": c.so_id,
            "rank": i + 1,
            "confidence": round(min(max(c.core_score, 0.0), 1.0), 2),
            "rationale": (
                "Deterministic fallback ranking (LLM output invalid after "
                f"{MAX_RETRIES} retries, or the OpenAI API was unreachable): "
                f"core_score {c.core_score:.2f} from product-match "
                f"{c.product_match_score:.2f}, proximity {c.proximity_score:.2f}, "
                f"load {c.load_score:.2f}, performance {c.performance_score:.2f}."
            ),
        }
        for i, c in enumerate(state["candidates"])
    ]
    return {**state, "ranking": ranking, "used_fallback": True}


def decide(state: CoverageState) -> CoverageState:
    if not state["candidates"]:
        return {
            **state,
            "decision": "hold",
            "assigned_so_id": None,
            "confidence": None,
            "rationale": "No certified candidate available for this territory's product mix.",
            "hold_reason": "no_eligible_candidates",
        }

    top = state["ranking"][0]
    confidence = float(top["confidence"])
    if confidence >= HOLD_CONFIDENCE_THRESHOLD:
        return {
            **state,
            "decision": "recommend",
            "assigned_so_id": top["so_id"],
            "confidence": confidence,
            "rationale": top["rationale"],
            "hold_reason": None,
        }
    return {
        **state,
        "decision": "hold",
        "assigned_so_id": None,
        "confidence": confidence,
        "rationale": top["rationale"],
        "hold_reason": (
            f"Top candidate confidence {confidence:.2f} is below the "
            f"{HOLD_CONFIDENCE_THRESHOLD:.2f} hold threshold — parked for manager review."
        ),
    }


def report(state: CoverageState) -> CoverageState:
    created_at = datetime.now(timezone.utc).isoformat()
    rep = build_report(state, created_at)
    save_assignment(state["conn"], state, rep, created_at)
    return {**state, "report": rep}


def route_after_report(state: CoverageState) -> str:
    return "notify" if state["decision"] == "recommend" else "__end__"


def notify(state: CoverageState) -> CoverageState:
    notify_manager(state["report"])
    return state


def build_graph():
    graph = StateGraph(CoverageState)
    graph.add_node("load_context", load_context)
    graph.add_node("rank", rank)
    graph.add_node("fallback", fallback)
    graph.add_node("decide", decide)
    graph.add_node("report", report)
    graph.add_node("notify", notify)

    graph.add_edge(START, "load_context")
    graph.add_conditional_edges(
        "load_context", route_after_load, {"rank": "rank", "decide": "decide"}
    )
    graph.add_conditional_edges(
        "rank", route_after_rank, {"rank": "rank", "decide": "decide", "fallback": "fallback"}
    )
    graph.add_edge("fallback", "decide")
    graph.add_edge("decide", "report")
    graph.add_conditional_edges(
        "report", route_after_report, {"notify": "notify", "__end__": END}
    )
    graph.add_edge("notify", END)
    return graph.compile()


def run_coverage_agent(conn, event_id: str) -> dict:
    app = build_graph()
    final_state = app.invoke({"conn": conn, "event_id": event_id})
    return final_state["report"]
