"""The model-driven ranking loop — tool-calling + inline tracing.

Replaces the old single `call_ranker` LLM call. Here the model *chooses* which
tools to call (coverage.tools) to investigate an absence event, then returns a
final ranking. Every step — each LLM turn and each tool call — is recorded into
a `trace` with tokens and latency, which the agent returns on EVERY run (no
Langfuse / external setup required). The LangGraph graph wraps this with the
hold/retry/deterministic-fallback structure; this module is just the loop.
"""

import json
import sqlite3
import time

from .llm import get_client
from .tools import OPENAI_TOOLS, run_tool
from ..config import settings

MAX_STEPS = 6

SYSTEM = """You are the Territory Coverage Agent for an FMCG/pharma field-force \
platform. A Sales Officer is absent and their territory needs a replacement.

Do NOT guess. First INVESTIGATE using the tools: look up the territory's \
requirements, list the candidate SOs, check their availability, pull the \
history of the promising ones, and score them. Call tools until you have enough \
evidence — then stop calling tools and reply.

Your final reply must be ONLY a JSON object of this exact shape, ranking the \
candidates you consider viable (best first), confidence 0-1 each:
{"ranking": [{"so_id": "SO-011", "rank": 1, "confidence": 0.82, "rationale": "grounded in the evidence you gathered"}]}
Ground every rationale in the tool results — do not invent facts."""


def _active_candidate_ids(conn: sqlite3.Connection, absent_so_id: str) -> set[str]:
    rows = conn.execute(
        "SELECT so_id FROM sales_officers WHERE status = 'active' AND so_id != ?",
        (absent_so_id,),
    ).fetchall()
    return {r["so_id"] for r in rows}


def _parse_ranking(text: str, valid_ids: set[str]) -> list[dict] | None:
    t = text.strip()
    if t.startswith("```"):
        t = t.strip("`")
        t = t[t.find("{") :] if "{" in t else t
    try:
        obj = json.loads(t)
    except Exception:
        return None
    ranking = obj.get("ranking")
    if not isinstance(ranking, list) or not ranking:
        return None
    cleaned = []
    for e in ranking:
        if not isinstance(e, dict) or e.get("so_id") not in valid_ids:
            continue
        cleaned.append(
            {
                "so_id": e["so_id"],
                "rank": int(e.get("rank", len(cleaned) + 1)),
                "confidence": float(e.get("confidence", 0.5)),
                "rationale": str(e.get("rationale", "")),
            }
        )
    if not cleaned:
        return None
    cleaned.sort(key=lambda x: x["rank"])
    for i, e in enumerate(cleaned):
        e["rank"] = i + 1
    return cleaned


def _summarize(result: dict) -> str:
    if "error" in result:
        return f"error: {result['error']}"
    if "candidates" in result:
        return f"{len(result['candidates'])} candidates"
    if "core_score" in result:
        return f"core_score={result['core_score']}"
    keys = [k for k in result if k not in ("so_id", "name")]
    return ", ".join(keys[:4])


def run_agentic_rank(conn: sqlite3.Connection, event_id: str) -> dict:
    """Run the tool-calling ranking loop. Returns {ranking, trace, used_fallback}.
    ranking is None if the model never produced a valid one within MAX_STEPS
    (the caller falls back deterministically)."""
    ev = conn.execute("SELECT * FROM absence_events WHERE event_id = ?", (event_id,)).fetchone()
    if ev is None:
        raise ValueError(f"no absence event {event_id!r}")
    absent_so, territory_id = ev["so_id"], ev["territory_id"]
    valid_ids = _active_candidate_ids(conn, absent_so)

    event_line = (
        f"Absence event {event_id}: SO {absent_so} is out (reason: {ev['reason']}, "
        f"from {ev['start_date']}). Territory to cover: {territory_id}."
    )

    # Gemini 3.x (via the OpenAI-compat endpoint) rejects an echoed assistant
    # functionCall that's missing its opaque thought_signature. So instead of
    # replaying tool-call turns, we fold each tool result into a running
    # "evidence" context as text and re-ask. The model still CHOOSES which tools
    # to call each turn (genuinely multi-step, model-driven) — we just never
    # send a prior functionCall back.
    trace: list[dict] = []
    evidence: list[str] = []
    seen: set[str] = set()
    client = get_client()
    ranking = None

    for step in range(1, MAX_STEPS + 1):
        last = step == MAX_STEPS
        ev_text = "\n".join(evidence) if evidence else "(nothing yet — start investigating)"
        messages = [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": event_line},
            {
                "role": "user",
                "content": (
                    f"Evidence gathered so far:\n{ev_text}\n\n"
                    + (
                        "Reply now with ONLY the final ranking JSON."
                        if last
                        else "Call more tools if you need more evidence, otherwise reply with ONLY the final ranking JSON."
                    )
                ),
            },
        ]
        t0 = time.perf_counter()
        completion = client.chat.completions.create(
            model=settings.gemini_model,
            messages=messages,
            **({} if last else {"tools": OPENAI_TOOLS}),
        )
        dt = round((time.perf_counter() - t0) * 1000)
        msg = completion.choices[0].message
        usage = completion.usage
        trace.append(
            {
                "step": step,
                "type": "llm",
                "name": settings.gemini_model,
                "tokens_in": getattr(usage, "prompt_tokens", None),
                "tokens_out": getattr(usage, "completion_tokens", None),
                "latency_ms": dt,
                "summary": f"{len(msg.tool_calls or [])} tool call(s)" if msg.tool_calls else "final answer",
            }
        )

        if msg.tool_calls and not last:
            for c in msg.tool_calls:
                try:
                    args = json.loads(c.function.arguments or "{}")
                except Exception:
                    args = {}
                key = f"{c.function.name}:{json.dumps(args, sort_keys=True)}"
                if key in seen:  # don't re-run the same lookup
                    continue
                seen.add(key)
                tt0 = time.perf_counter()
                result = run_tool(conn, c.function.name, args)
                tdt = round((time.perf_counter() - tt0) * 1000)
                trace.append(
                    {
                        "step": step,
                        "type": "tool",
                        "name": c.function.name,
                        "args": args,
                        "latency_ms": tdt,
                        "summary": _summarize(result),
                    }
                )
                evidence.append(f"{c.function.name}({json.dumps(args)}) -> {json.dumps(result)}")
            continue

        ranking = _parse_ranking(msg.content or "", valid_ids)
        break

    return {"ranking": ranking, "trace": trace, "used_fallback": ranking is None}
