r"""Week-1 "raw loop": the same idea as our LangGraph agent, written by hand with
NO agent framework - just the official Anthropic SDK and a while-loop.

Why it exists: to learn what an agent framework actually does for us, and to
justify choosing LangGraph (see DECISIONS.md).

    user question
         |
         v
    +-> ask Claude (with tool descriptions) ---- plain answer ----> done
    |        | wants a tool
    |        v
    +-- run the tool in Python, send the result back
        (stop after MAX_STEPS model calls, no matter what)

Two read-only tools only: get_training_status and list_courses. They call the
same tested service layer, so permissions (RBAC) still apply.

Run (Windows, from the project folder; needs ANTHROPIC_API_KEY in .env):
  .venv\Scripts\python -m raw_loop.agent --user arjun "Which of my courses are overdue?"
  .venv\Scripts\python -m raw_loop.agent --user priya "Show Divya's training and list the Technical courses"
"""
import argparse
import json
import sys
import time
from datetime import datetime

from app.agent.trace import PRICES, TRACE_DIR
from app.config import get_settings
from app.db.models import Employee
from app.db.seed import ensure_seeded
from app.db.session import session_scope
from app.security.auth import CurrentUser, authenticate
from app.security.rbac import PermissionDenied
from app.services import courses, employees, training
from app.services.errors import ServiceError

MAX_STEPS = 6  # max model calls per question - stops runaway loops

SYSTEM = """You are the TechJays Training Assistant. Answer questions about employee \
training using the tools. Never invent courses or statuses. If a tool returns an error, \
explain it plainly. Logged-in user: {name} ({role}). Keep answers short."""

# Tool descriptions written by hand as JSON Schema (a framework generates these for us).
TOOLS = [
    {
        "name": "get_training_status",
        "description": "Get an employee's courses grouped as completed, pending, overdue and "
                       "pending approval. Leave `employee` empty for the logged-in user's own training.",
        "input_schema": {
            "type": "object",
            "properties": {"employee": {"type": "string",
                                        "description": "Employee name or code, e.g. 'Arjun' or 'E004'. Empty = me."}},
        },
    },
    {
        "name": "list_courses",
        "description": "List the training course catalogue, optionally filtered by category "
                       "(Compliance, Engineering, Technical, Quality, DevOps, Leadership, Elective).",
        "input_schema": {
            "type": "object",
            "properties": {"category": {"type": "string"}},
        },
    },
]


def run_tool(actor: CurrentUser, name: str, args: dict) -> tuple[str, bool]:
    """Run one tool. Returns (result text, is_error). Errors go back to the model as text."""
    try:
        with session_scope() as s:
            if name == "get_training_status":
                who = (args.get("employee") or "").strip()
                if who:
                    emp = employees.get_employee(s, actor, who)
                elif actor.employee_id is not None:
                    emp = s.get(Employee, actor.employee_id)
                else:
                    return "ERROR: the logged-in user has no employee profile.", True
                return json.dumps(training.training_status(s, actor, emp), default=str), False
            if name == "list_courses":
                rows = courses.list_courses(s, args.get("category") or None)
                return json.dumps([courses.to_dict(c) for c in rows], default=str), False
        return f"ERROR: unknown tool {name!r}", True
    except PermissionDenied as e:
        return f"ERROR (not authorized): {e}", True
    except ServiceError as e:
        return f"ERROR: {e}", True


def run_agent(actor: CurrentUser, question: str, client=None, model: str | None = None,
              max_steps: int = MAX_STEPS, log=print) -> dict:
    """The whole agent loop. Returns {"answer", "steps", "stopped_by", "trace"}."""
    if client is None:
        import anthropic
        client = anthropic.Anthropic(api_key=get_settings().anthropic_api_key, max_retries=2, timeout=120)
    model = model or get_settings().llm_model
    system = SYSTEM.format(name=actor.display_name, role=actor.role.value)
    messages = [{"role": "user", "content": question}]
    trace = []

    for step in range(1, max_steps + 1):
        t0 = time.perf_counter()
        resp = client.messages.create(model=model, max_tokens=4000, system=system,
                                      tools=TOOLS, messages=messages)
        ms = round((time.perf_counter() - t0) * 1000)
        calls = [b for b in resp.content if b.type == "tool_use"]
        trace.append({"type": "model_call", "step": step, "latency_ms": ms, "stop_reason": resp.stop_reason,
                      "input_tokens": resp.usage.input_tokens, "output_tokens": resp.usage.output_tokens,
                      "tool_calls": [c.name for c in calls]})
        log(f"  {step}. MODEL {ms:>6} ms  in={resp.usage.input_tokens} out={resp.usage.output_tokens}"
            f"  stop={resp.stop_reason}  -> {', '.join(c.name for c in calls) or 'answer'}")

        if resp.stop_reason != "tool_use":  # end_turn, max_tokens, refusal ... -> finished
            answer = "".join(b.text for b in resp.content if b.type == "text")
            if resp.stop_reason == "refusal":
                answer = answer or "The model declined to answer this request."
            return {"answer": answer, "steps": step, "stopped_by": resp.stop_reason, "trace": trace}

        # Keep the model's turn (with its tool_use blocks), then answer every tool call.
        messages.append({"role": "assistant", "content": resp.content})
        results = []
        for c in calls:
            t1 = time.perf_counter()
            text, is_err = run_tool(actor, c.name, c.input or {})
            tms = round((time.perf_counter() - t1) * 1000)
            trace.append({"type": "tool_call", "name": c.name, "args": c.input, "latency_ms": tms,
                          "error": is_err, "result": text[:300]})
            log(f"     TOOL  {tms:>6} ms  {c.name}({c.input}) => {'ERR ' if is_err else ''}{text[:120]}")
            results.append({"type": "tool_result", "tool_use_id": c.id, "content": text, "is_error": is_err})
        messages.append({"role": "user", "content": results})

    return {"answer": f"Stopped: reached the limit of {max_steps} steps without a final answer.",
            "steps": max_steps, "stopped_by": "max_steps", "trace": trace}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Raw agent loop (no framework)")
    p.add_argument("--user", required=True)
    p.add_argument("--password", default="Demo@123")
    p.add_argument("--max-steps", type=int, default=MAX_STEPS)
    p.add_argument("question", nargs="+")
    a = p.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    s = get_settings()
    if s.llm_provider != "anthropic" or not s.anthropic_api_key:
        print("The raw loop uses the Anthropic SDK directly: set LLM_PROVIDER=anthropic and ANTHROPIC_API_KEY in .env")
        return 1

    ensure_seeded()
    with session_scope() as db:
        actor = authenticate(db, a.user, a.password)
    if not actor:
        print("Login failed: wrong username or password.")
        return 1
    question = " ".join(a.question)
    print(f"RAW LOOP · {actor.display_name} ({actor.role.value}) · {s.llm_model}\nQ: {question}")
    r = run_agent(actor, question, max_steps=a.max_steps)
    tin = sum(t.get("input_tokens", 0) for t in r["trace"])
    tout = sum(t.get("output_tokens", 0) for t in r["trace"])
    pin, pout = PRICES.get(s.llm_model, (0, 0))
    cost = round((tin * pin + tout * pout) / 1_000_000, 6)
    print(f"TOTAL {r['steps']} model calls · {tin}+{tout} tokens · ${cost:.4f} · stopped_by={r['stopped_by']}")
    TRACE_DIR.mkdir(exist_ok=True)
    path = TRACE_DIR / f"{datetime.now():%Y%m%d-%H%M%S}-raw-loop.json"
    path.write_text(json.dumps({"runner": "raw_loop", "user": a.user, "model": s.llm_model, "input": question,
                                "answer": r["answer"], "stopped_by": r["stopped_by"], "steps": r["trace"],
                                "totals": {"model_calls": r["steps"], "input_tokens": tin,
                                           "output_tokens": tout, "cost_usd": cost}},
                               indent=2, default=str, ensure_ascii=False), encoding="utf-8")
    print(f"Trace saved: traces/{path.name}")
    print(f"\n🤖 {r['answer']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
