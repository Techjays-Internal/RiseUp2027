"""Framework-FREE variant of the Coverage Agent — a hand-rolled tool loop.

This is the control group for the framework decision (see DECISIONS.md): the
*same* model-selected tools as the LangGraph version (app/coverage/tools.py),
but the agent loop, the max-steps budget, the retry, the hold/recommend branch
and the deterministic fallback are all wired BY HAND here, with no LangGraph.

Run it:  python -m variants.raw_tool_loop EVT-0001

What was tedious to hand-roll (vs LangGraph), recorded for DECISIONS.md:
  - State threading: every step passes an ad-hoc dict around; there's no typed
    channel, so a renamed key fails silently downstream.
  - The branch/retry/fallback is a nest of if/else at the bottom. In LangGraph
    these are declarative edges (route_after_rank, route_after_load) you can
    read and draw; here you re-derive the state machine from control flow.
  - Loop termination is fragile: forget to break, or mis-handle the "no tool
    calls" turn, and you either loop to the step cap or exit with no ranking.
  - No built-in trace/visualisation — we accumulate `trace` manually.
What was NICE about hand-rolling: no dependency, trivial to step through in a
debugger, and the whole agent is one readable file.
"""

import json
import sqlite3
import sys
import time

# Reuse the real tools + LLM client — only the orchestration is framework-free.
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.coverage.llm import get_client  # noqa: E402
from app.coverage.tools import OPENAI_TOOLS, run_tool  # noqa: E402
from app.coverage.agent_loop import SYSTEM, _parse_ranking, _summarize  # noqa: E402
from app.config import settings  # noqa: E402

MAX_STEPS = 6
HOLD_THRESHOLD = 0.55


def run_raw(conn: sqlite3.Connection, event_id: str) -> dict:
    ev = conn.execute("SELECT * FROM absence_events WHERE event_id = ?", (event_id,)).fetchone()
    if ev is None:
        raise ValueError(f"no absence event {event_id!r}")
    absent_so, territory_id = ev["so_id"], ev["territory_id"]
    valid_ids = {
        r["so_id"]
        for r in conn.execute(
            "SELECT so_id FROM sales_officers WHERE status='active' AND so_id != ?", (absent_so,)
        ).fetchall()
    }

    event_line = f"Absence event {event_id}: SO {absent_so} out. Cover territory {territory_id}."
    client = get_client()
    trace, evidence, seen, ranking = [], [], set(), None

    # --- hand-rolled tool loop (the part LangGraph would own) ---
    for step in range(1, MAX_STEPS + 1):
        last = step == MAX_STEPS
        ev_text = "\n".join(evidence) or "(nothing yet)"
        messages = [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": event_line},
            {"role": "user", "content": f"Evidence so far:\n{ev_text}\n\n"
             + ("Reply with ONLY the final ranking JSON." if last
                else "Call tools for more evidence, or reply with ONLY the final ranking JSON.")},
        ]
        t0 = time.perf_counter()
        comp = client.chat.completions.create(
            model=settings.gemini_model, messages=messages,
            **({} if last else {"tools": OPENAI_TOOLS}),
        )
        msg = comp.choices[0].message
        trace.append({"step": step, "type": "llm", "latency_ms": round((time.perf_counter() - t0) * 1000),
                      "tokens_in": comp.usage.prompt_tokens, "tokens_out": comp.usage.completion_tokens,
                      "summary": f"{len(msg.tool_calls or [])} tool call(s)" if msg.tool_calls else "final"})
        if msg.tool_calls and not last:
            for c in msg.tool_calls:
                try:
                    args = json.loads(c.function.arguments or "{}")
                except Exception:
                    args = {}
                key = f"{c.function.name}:{json.dumps(args, sort_keys=True)}"
                if key in seen:
                    continue
                seen.add(key)
                result = run_tool(conn, c.function.name, args)
                trace.append({"step": step, "type": "tool", "name": c.function.name,
                              "args": args, "summary": _summarize(result)})
                evidence.append(f"{c.function.name}({json.dumps(args)}) -> {json.dumps(result)}")
            continue
        ranking = _parse_ranking(msg.content or "", valid_ids)
        break

    # --- hand-wired decision + fallback (LangGraph's decide/fallback nodes) ---
    used_fallback = ranking is None
    if used_fallback:
        # crude deterministic fallback: score every candidate with the tool
        scored = [
            {**run_tool(conn, "score_candidate", {"so_id": sid, "territory_id": territory_id}), "so_id": sid}
            for sid in valid_ids
        ]
        scored.sort(key=lambda s: s.get("core_score", 0), reverse=True)
        ranking = [{"so_id": s["so_id"], "rank": i + 1, "confidence": s.get("core_score", 0.0),
                    "rationale": "deterministic fallback (no valid LLM ranking)"}
                   for i, s in enumerate(scored)]

    top = ranking[0]
    if top["confidence"] >= HOLD_THRESHOLD:
        decision = {"decision": "recommend", "assigned_so_id": top["so_id"], "confidence": top["confidence"]}
    else:
        decision = {"decision": "hold", "assigned_so_id": None, "confidence": top["confidence"],
                    "hold_reason": f"top confidence {top['confidence']:.2f} < {HOLD_THRESHOLD}"}

    return {**decision, "event_id": event_id, "ranking": ranking,
            "used_fallback": used_fallback, "trace": trace}


if __name__ == "__main__":
    from app.coverage.db import get_connection

    event = sys.argv[1] if len(sys.argv) > 1 else "EVT-0001"
    out = run_raw(get_connection(), event)
    print(json.dumps({k: v for k, v in out.items() if k != "trace"}, indent=2))
    print(f"\n{len(out['trace'])} trace steps "
          f"({sum(1 for t in out['trace'] if t['type']=='tool')} tool calls, "
          f"{sum(1 for t in out['trace'] if t['type']=='llm')} llm calls)")
