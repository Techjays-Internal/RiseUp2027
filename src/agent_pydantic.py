"""Framework spike: the same agent, rebuilt on Pydantic AI.

Same contract as src/agent.py - run(scenario_id) returns the same dict and
writes the same trace format - so run_eval.py can drive either and the
comparison is like for like.

The spike is scored against the five friction points the raw loop produced
(DECISIONS.md, "Raw loop built by hand"), not against the documentation:

  1. message plumbing          2. tool schemas and dispatch
  3. conversation state        4. telemetry
  5. error paths

One thing is deliberately NOT carried over. The raw loop passes the constraint
set as a JSON string because SubAPI emulates tool calling and nested schemas
were fragile. Here the tool takes a typed list[Constraint] and lets the
framework generate the schema - which is the whole point of using one. Whether
that survives emulated tool calling is the question the spike exists to answer.

    python src/agent_pydantic.py S001
"""
import argparse, json, os, sys, time
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
sys.path.insert(0, str(Path(__file__).parent))
from pydantic import BaseModel, Field  # noqa: E402
from pydantic_ai import Agent, RunContext  # noqa: E402
from pydantic_ai.models.openai import OpenAIChatModel  # noqa: E402
from pydantic_ai.providers.openai import OpenAIProvider  # noqa: E402

import pricing  # noqa: E402
from agent import args_sha  # noqa: E402  - one definition, both loops
from solver import load_scenario  # noqa: E402
from tools import dispatch  # noqa: E402


class Constraint(BaseModel):
    """One business rule in formal form. Omitted scope fields mean everywhere."""
    type: Literal["no_discount", "max_discount", "min_occupancy", "budget_share_cap"]
    value: float | None = Field(None, description="0..1, required except for no_discount")
    segment: str | None = None
    room_type: str | None = None
    dates: list[str] | None = Field(None, description="ISO dates, omit for all dates")


SYSTEM = """You are a hotel revenue operations assistant.

You are given business rules written in prose by a revenue manager. Translate
them into a formal constraint set, confirm it is satisfiable, and then produce
an allocation.

Rules of engagement:
- Capture every stated rule. Do not invent constraints nobody stated.
- Call validate_constraints before solve.
- If the set is infeasible, do not quietly drop a rule. Report which rules
  conflict and say which one would have to be relaxed, and why you chose it.
- If a rule is ambiguous, pick the literal reading and say it was ambiguous.
- Finish with a short plain-text summary. No tool call on your final message."""


class Deps:
    def __init__(self, scenario_id):
        self.scenario_id = scenario_id
        self.submitted = None      # last constraint set submitted - the graded output
        self.solved_ok = False
        self.tool_events = []


def build_agent():
    model = OpenAIChatModel(
        os.getenv("OPENAI_MODEL", "claude"),
        provider=OpenAIProvider(
            base_url=os.getenv("OPENAI_BASE_URL", "http://127.0.0.1:8787/v1"),
            api_key=os.getenv("OPENAI_API_KEY", "local-dev"),
        ),
    )
    agent = Agent(model, deps_type=Deps, system_prompt=SYSTEM, retries=2)

    def _record(ctx, name, args, t1):
        result = dispatch(name, args, ctx.deps.scenario_id)
        ctx.deps.tool_events.append({
            "kind": "tool_call", "tool": name,
            "latency_ms": int((time.perf_counter() - t1) * 1000),
            "args_sha": args_sha(args),
            "args_preview": str(args)[:300],
            "result_preview": json.dumps(result)[:400]})
        return result

    @agent.tool
    def get_scenario_data(ctx: RunContext[Deps]) -> dict:
        """Dates, segments, room types, capacity, prices, elasticities, budget
        and baseline occupancy for the scenario."""
        return _record(ctx, "get_scenario_data", {}, time.perf_counter())

    @agent.tool
    def validate_constraints(ctx: RunContext[Deps], constraints: list[Constraint]) -> dict:
        """Check whether a constraint set is satisfiable. Returns feasible=true, or
        feasible=false with the constraints causing the conflict."""
        payload = [c.model_dump(exclude_none=True) for c in constraints]
        ctx.deps.submitted = payload
        return _record(ctx, "validate_constraints",
                       {"constraints_json": json.dumps(payload)}, time.perf_counter())

    @agent.tool
    def solve(ctx: RunContext[Deps], constraints: list[Constraint]) -> dict:
        """Find the revenue-maximising allocation under a feasible constraint set."""
        payload = [c.model_dump(exclude_none=True) for c in constraints]
        ctx.deps.submitted = payload
        r = _record(ctx, "solve", {"constraints_json": json.dumps(payload)},
                    time.perf_counter())
        if "error" not in r:
            ctx.deps.solved_ok = True
        return r

    return agent


def run(scenario_id, model=None):
    sc = load_scenario(scenario_id)
    agent = build_agent()
    deps = Deps(scenario_id)
    rules = "\n".join("- " + r for r in sc["business_rules_prose"])
    prompt = (f"Scenario {scenario_id} - {sc['hotel']}.\n"
              f"Discount budget: INR {sc['budget']:,}.\n\n"
              f"Business rules from the revenue manager:\n{rules}\n\n"
              f"Call get_scenario_data for the numbers.")

    t0 = time.perf_counter()
    result = agent.run_sync(prompt, deps=deps)
    wall_ms = int((time.perf_counter() - t0) * 1000)

    u = result.usage  # property in 2.x, not a method
    priced_model = os.getenv("OPENAI_MODEL", "claude")
    totals = {"prompt_tokens": u.input_tokens, "completion_tokens": u.output_tokens,
              "latency_ms": wall_ms,
              "cost_usd": pricing.cost_usd(u.input_tokens, u.output_tokens,
                                           priced_model)}

    # Rebuild a per-step trace from the message history the framework kept.
    trace, step = [], 0
    for m in result.all_messages():
        if type(m).__name__ != "ModelResponse":
            continue
        step += 1
        calls = [p.tool_name for p in m.parts if type(p).__name__ == "ToolCallPart"]
        text = "".join(p.content for p in m.parts if type(p).__name__ == "TextPart")
        mu = getattr(m, "usage", None)
        p_tok = getattr(mu, "input_tokens", None)
        c_tok = getattr(mu, "output_tokens", None)
        # Per-step cost is only as good as the per-step usage the framework
        # chose to expose. Where it reports none, the step costs None rather
        # than zero - an unknown is not a free call.
        trace.append({"step": step, "kind": "model_call",
                      "latency_ms": None,  # not exposed without instrumentation
                      "prompt_tokens": p_tok,
                      "completion_tokens": c_tok,
                      "cost_usd": (pricing.cost_usd(p_tok, c_tok, priced_model)
                                   if p_tok is not None else None),
                      "tool_calls": calls, "content": text[:400]})
    trace.extend(deps.tool_events)

    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = Path("traces"); out.mkdir(exist_ok=True)
    path = out / (scenario_id + "-pydantic-" + run_id + ".jsonl")
    with path.open("w", encoding="utf-8") as fh:
        fh.write(json.dumps({"scenario": scenario_id, "framework": "pydantic-ai",
                             "requests": u.requests, "totals": totals,
                             "price_basis": pricing.basis(priced_model)}) + "\n")
        for ev in trace:
            fh.write(json.dumps(ev) + "\n")

    return {"final": result.output, "stop_reason": "completed", "totals": totals,
            "constraints": deps.submitted, "claimed_feasible": deps.solved_ok,
            "trace_path": str(path), "steps": u.requests}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("scenario")
    args = ap.parse_args()
    r = run(args.scenario)
    print("=" * 70)
    print(r["final"] or "(no final message)")
    print("=" * 70)
    t = r["totals"]
    print(f"steps={r['steps']}  tokens={t['prompt_tokens']}+{t['completion_tokens']}  "
          f"latency={t['latency_ms']}ms  "
          f"cost={pricing.fmt(t['cost_usd'])} (notional)")
    print("constraints submitted:", len(r["constraints"] or []))
    print("trace:", r["trace_path"])


if __name__ == "__main__":
    main()
