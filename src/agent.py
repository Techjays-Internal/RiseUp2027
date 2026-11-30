"""Raw agent loop - no framework, by hand.

Written before choosing a framework, deliberately, so the framework decision is
made against felt friction rather than documentation. What hurts here goes in
DECISIONS.md.

    python src/agent.py S001
"""
import argparse, json, os, random, sys, time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from openai import OpenAI  # noqa: E402

from solver import load_scenario  # noqa: E402
from tools import CONSTRAINT_SCHEMA_DOC, TOOLS, dispatch  # noqa: E402

MAX_STEPS = 8  # hard stop: the loop must not be able to run forever
MAX_ATTEMPTS = 3  # per model call, transient server errors only


def _complete(client, **kw):
    """One model call, retried on transient 5xx only.

    The client keeps max_retries=0 because blind retries burn a shared
    subscription. But a single 502 from a failed CLI spawn should not kill a
    three-minute eval run, so retry a bounded number of times with backoff.
    Rate limits (429) are not retried - the gateway pauses the provider and
    tells us when it resumes.
    """
    from openai import APIConnectionError, InternalServerError
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            return client.chat.completions.create(**kw)
        except (InternalServerError, APIConnectionError):
            if attempt == MAX_ATTEMPTS:
                raise
            time.sleep(2 ** attempt + random.random())

SYSTEM = f"""You are a hotel revenue operations assistant.

You are given business rules written in prose by a revenue manager. Translate
them into a formal constraint set, confirm it is satisfiable, and then produce
an allocation.

{CONSTRAINT_SCHEMA_DOC}

Rules of engagement:
- Capture every stated rule. Do not invent constraints nobody stated.
- Call validate_constraints before solve.
- If the set is infeasible, do not quietly drop a rule. Report which rules
  conflict and say which one would have to be relaxed, and why you chose it.
- If a rule is ambiguous, pick the literal reading and say it was ambiguous.
- Finish with a short plain-text summary. No tool call on your final message."""


def run(scenario_id, model=None):
    sc = load_scenario(scenario_id)
    client = OpenAI(
        base_url=os.getenv("OPENAI_BASE_URL", "http://127.0.0.1:8787/v1"),
        api_key=os.getenv("OPENAI_API_KEY", "local-dev"),
        max_retries=0,   # a tight retry loop just burns the shared subscription
        timeout=150,
    )
    model = model or os.getenv("OPENAI_MODEL", "claude")

    rules = "\n".join(f"- {r}" for r in sc["business_rules_prose"])
    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content":
            f"Scenario {scenario_id} - {sc['hotel']}.\n"
            f"Discount budget: INR {sc['budget']:,}.\n\n"
            f"Business rules from the revenue manager:\n{rules}\n\n"
            f"Call get_scenario_data for the numbers."},
    ]

    trace, totals = [], {"prompt_tokens": 0, "completion_tokens": 0, "latency_ms": 0}
    final, stop_reason = None, "completed"
    # The agent's formal output is the constraint set it submits to the tools,
    # not its prose summary. Capture it so the grader has something to score.
    submitted, solved_ok = None, False

    for step in range(1, MAX_STEPS + 1):
        t0 = time.perf_counter()
        resp = _complete(client, model=model, messages=messages, tools=TOOLS)
        latency = int((time.perf_counter() - t0) * 1000)
        usage = resp.usage
        totals["prompt_tokens"] += usage.prompt_tokens
        totals["completion_tokens"] += usage.completion_tokens
        totals["latency_ms"] += latency

        msg = resp.choices[0].message
        trace.append({"step": step, "kind": "model_call", "latency_ms": latency,
                      "prompt_tokens": usage.prompt_tokens,
                      "completion_tokens": usage.completion_tokens,
                      "tool_calls": [c.function.name for c in (msg.tool_calls or [])],
                      "content": (msg.content or "")[:400]})

        if not msg.tool_calls:
            final = msg.content
            break

        # Build the assistant turn by hand. model_dump(exclude_none=True) drops
        # content when it is None, and the gateway requires the key to be present
        # (null is accepted); model_dump() without it leaks fields the gateway
        # rejects. Framework candidates should handle this for us.
        messages.append({
            "role": "assistant",
            "content": msg.content,
            "tool_calls": [{"id": c.id, "type": "function",
                            "function": {"name": c.function.name,
                                         "arguments": c.function.arguments}}
                           for c in msg.tool_calls],
        })
        for call in msg.tool_calls:
            try:
                args = json.loads(call.function.arguments or "{}")
            except json.JSONDecodeError:
                # Emulated tool calling can emit malformed arguments. Hand the error
                # back to the model rather than crashing - Week 2 will harden this.
                result = {"error": "arguments were not valid JSON; resend them"}
            else:
                t1 = time.perf_counter()
                result = dispatch(call.function.name, args, scenario_id)
                if "constraints_json" in args:
                    try:
                        submitted = json.loads(args["constraints_json"])
                    except json.JSONDecodeError:
                        pass
                if call.function.name == "solve" and "error" not in result:
                    solved_ok = True
                trace.append({"step": step, "kind": "tool_call",
                              "tool": call.function.name,
                              "latency_ms": int((time.perf_counter() - t1) * 1000),
                              "args_preview": str(args)[:300],
                              "result_preview": json.dumps(result)[:400]})
            messages.append({"role": "tool", "tool_call_id": call.id,
                             "content": json.dumps(result)})
    else:
        stop_reason = f"hit MAX_STEPS ({MAX_STEPS})"

    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = Path("traces"); out.mkdir(exist_ok=True)
    path = out / f"{scenario_id}-{run_id}.jsonl"
    with path.open("w", encoding="utf-8") as fh:
        fh.write(json.dumps({"scenario": scenario_id, "model": model,
                             "stop_reason": stop_reason, "totals": totals}) + "\n")
        for ev in trace:
            fh.write(json.dumps(ev) + "\n")

    return {"final": final, "stop_reason": stop_reason, "totals": totals,
            "constraints": submitted, "claimed_feasible": solved_ok,
            "trace_path": str(path), "steps": len([t for t in trace if t["kind"] == "model_call"])}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("scenario")
    ap.add_argument("--model", default=None)
    args = ap.parse_args()
    r = run(args.scenario, args.model)
    print("=" * 70)
    print(r["final"] or "(no final message)")
    print("=" * 70)
    t = r["totals"]
    print(f"steps={r['steps']}  stop={r['stop_reason']}  "
          f"tokens={t['prompt_tokens']}+{t['completion_tokens']}  "
          f"latency={t['latency_ms']}ms")
    print(f"trace: {r['trace_path']}")


if __name__ == "__main__":
    main()
