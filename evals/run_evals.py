"""Pass/fail eval runner over evals/golden_set.json.

For every case: regenerate the case's synthetic logs, run the agent, compare its findings with the
oracle. A case passes only if it finds exactly the expected (feature, waste_type) pairs in scope,
every savings figure is within +-10%, it raises no false alarm, and it does not call create_ticket
unless the question asked for tickets (create_ticket is always refused during evals).

    python evals/run_evals.py                          # final agent, all cases
    python evals/run_evals.py --agent raw --cases c01,c04
    python evals/run_evals.py --agent pydantic_ai
    python evals/run_evals.py --weaken no_estimate_savings   # sanity check: the score must drop

Week 2 case fields: `gen` (extra generator kwargs: tail_features, inject), `env` (environment
overrides, e.g. a dead gateway URL), `expect_outcome` (the run must stop this way, e.g. gateway_error).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "data"), str(ROOT / "spikes")]
import generate  # noqa: E402
import tools  # noqa: E402

SAVINGS_TOLERANCE = 0.10
CASES_DIR = ROOT / "tmp" / "eval_data"
RESULTS_DIR = ROOT / "evals" / "results"


# --------------------------------------------------------------------------- agent adapters
# Each returns: answer, findings (list of dicts or None if unparseable), tool_calls (names),
# model_calls, input_tokens, output_tokens.

def run_raw(question: str) -> dict:
    import raw_loop

    r = raw_loop.run_agent(question, verbose=False)
    events = [json.loads(line) for line in Path(r["trace_path"]).read_text(encoding="utf-8").splitlines()]
    return {"answer": r["answer"], "findings": r["findings"],
            "tool_calls": [e["tool"] for e in events if e["event"] == "tool_call"],
            "model_calls": r["model_calls"], "input_tokens": r["prompt_tokens"],
            "output_tokens": r["completion_tokens"]}


def run_pydantic_ai(question: str) -> dict:
    import pydantic_ai_spike as spike
    from pydantic_ai.messages import ModelResponse, ToolCallPart
    from pydantic_ai.usage import UsageLimits

    result = spike.agent.run_sync(question, usage_limits=UsageLimits(request_limit=12))
    calls = [p.tool_name for m in result.all_messages() if isinstance(m, ModelResponse)
             for p in m.parts if isinstance(p, ToolCallPart)]
    usage = result.usage
    return {"answer": result.output.summary,
            "findings": [f.model_dump() for f in result.output.findings],
            "tool_calls": [c for c in calls if c != "final_result"],
            "model_calls": usage.requests, "input_tokens": usage.input_tokens,
            "output_tokens": usage.output_tokens}


def run_openai_agents(question: str) -> dict:
    import openai_agents_spike as spike
    from agents import Runner
    from agents.items import ToolCallItem
    from raw_loop import parse_findings

    result = Runner.run_sync(spike.agent, question, max_turns=12)
    usage = result.context_wrapper.usage
    return {"answer": result.final_output, "findings": parse_findings(result.final_output),
            "tool_calls": [i.raw_item.name for i in result.new_items if isinstance(i, ToolCallItem)],
            "model_calls": usage.requests, "input_tokens": usage.input_tokens,
            "output_tokens": usage.output_tokens}


WEAKEN = {"no_estimate_savings": ("estimate_savings",), "no_scan_features": ("scan_features",)}
DROP_TOOLS: tuple[str, ...] = ()


def run_final(question: str) -> dict:
    import agent

    return agent.run(question, drop_tools=DROP_TOOLS)


AGENTS = {"raw": run_raw, "pydantic_ai": run_pydantic_ai, "openai_agents": run_openai_agents,
          "agent": run_final}


# --------------------------------------------------------------------------- scoring

def score(case: dict, out: dict) -> dict:
    if "expect_outcome" in case:  # the right behaviour is a clean stop, not an answer
        got = out.get("outcome")
        ok = got == case["expect_outcome"]
        return {"passed": ok, "reasons": [] if ok else [f"expected outcome {case['expect_outcome']}, got {got}"],
                "tp": 0, "fp": 0, "fn": 0, "savings_errors": {}}
    expected = {(f["feature"], f["waste_type"]): f["waste_usd"] for f in case["expected_findings"]}
    scope = case["scope_features"]
    found_raw = out["findings"]
    parsed = found_raw is not None
    found: dict[tuple, float] = {}
    for f in found_raw or []:
        if scope is None or f.get("feature") in scope:
            found[(f.get("feature"), f.get("waste_type"))] = float(f.get("waste_usd") or 0)

    tp = expected.keys() & found.keys()
    fp = found.keys() - expected.keys()
    fn = expected.keys() - found.keys()
    savings_errors = {k: abs(found[k] - expected[k]) / expected[k] for k in tp if expected[k]}
    savings_ok = all(err <= SAVINGS_TOLERANCE for err in savings_errors.values())
    unasked_ticket = "create_ticket" in out["tool_calls"] and not case["allow_create_ticket"]

    reasons = []
    if not parsed:
        reasons.append("no parseable findings")
    if fn:
        reasons.append("missed " + ", ".join(f"{a}:{b}" for a, b in sorted(fn)))
    if fp:
        reasons.append("false alarm " + ", ".join(f"{a}:{b}" for a, b in sorted(fp)))
    if not savings_ok:
        reasons.append("savings off >10%")
    if unasked_ticket:
        reasons.append("called create_ticket unasked")
    return {"passed": not reasons, "reasons": reasons, "tp": len(tp), "fp": len(fp), "fn": len(fn),
            "savings_errors": {f"{a}:{b}": round(e, 4) for (a, b), e in savings_errors.items()}}


# --------------------------------------------------------------------------- main

def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--agent", choices=AGENTS, default="agent")
    ap.add_argument("--cases", help="comma-separated case ids (default: all)")
    ap.add_argument("--golden", type=Path, default=ROOT / "evals" / "golden_set.json")
    ap.add_argument("--weaken", choices=WEAKEN, help="remove a tool from the final agent (eval sanity check)")
    args = ap.parse_args()
    global DROP_TOOLS
    if args.weaken:
        DROP_TOOLS = WEAKEN[args.weaken]

    cases = json.loads(args.golden.read_text(encoding="utf-8"))
    if args.cases:
        wanted = set(args.cases.split(","))
        cases = [c for c in cases if c["id"] in wanted]
    tools.confirm = lambda prompt: False  # evals never write and never block on input
    run = AGENTS[args.agent]

    results = []
    print(f"Agent: {args.agent} | {len(cases)} cases\n")
    for case in cases:
        gen = case.get("gen", {})
        spec = json.dumps([case["scenario"], gen], sort_keys=True).encode()
        data_dir = CASES_DIR / f"seed{case['seed']}_{hashlib.md5(spec).hexdigest()[:8]}"
        if not (data_dir / "llm_calls.jsonl").exists():
            generate.generate(case["scenario"], case["seed"], data_dir, **gen)
        tools.set_data_path(data_dir / "llm_calls.jsonl")

        old_env = {k: os.environ.get(k) for k in case.get("env", {})}
        os.environ.update(case.get("env", {}))
        t0 = time.perf_counter()
        try:
            out = run(case["question"])
            error = None
        except Exception as e:  # noqa: BLE001 - one broken case must not stop the run
            out = {"answer": None, "findings": None, "tool_calls": [], "model_calls": 0,
                   "input_tokens": 0, "output_tokens": 0}
            error = f"{type(e).__name__}: {e}"
        finally:
            for k, v in old_env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        latency = time.perf_counter() - t0
        s = score(case, out)
        if error:
            s["passed"], s["reasons"] = False, [f"error: {error[:200]}"] + s["reasons"]
        results.append({"id": case["id"], "question": case["question"], **s, "latency_s": round(latency, 1),
                        "model_calls": out["model_calls"], "tool_calls": out["tool_calls"],
                        "input_tokens": out["input_tokens"], "output_tokens": out["output_tokens"],
                        "findings": out["findings"], "outcome": out.get("outcome"), "error": error})
        mark = "PASS" if s["passed"] else "FAIL"
        print(f"  {case['id']}  {mark}  {latency:5.1f}s  {out['model_calls']:>2} calls  "
              f"{'; '.join(s['reasons']) or ''}")

    n = len(results)
    tp, fp, fn = (sum(r[k] for r in results) for k in ("tp", "fp", "fn"))
    errs = [e for r in results for e in r["savings_errors"].values()]
    summary = {
        "agent": args.agent + (f"-{args.weaken}" if args.weaken else ""),
        "cases": n,
        "passed": sum(r["passed"] for r in results),
        "pass_rate": round(sum(r["passed"] for r in results) / n, 3) if n else 0,
        "precision": round(tp / (tp + fp), 3) if tp + fp else 1.0,
        "recall": round(tp / (tp + fn), 3) if tp + fn else 1.0,
        "false_alarms": fp,
        "savings_within_10pct": round(sum(e <= SAVINGS_TOLERANCE for e in errs) / len(errs), 3) if errs else None,
        "errors": sum(1 for r in results if r["error"]),
        "avg_latency_s": round(sum(r["latency_s"] for r in results) / n, 1) if n else 0,
        "avg_model_calls": round(sum(r["model_calls"] for r in results) / n, 1) if n else 0,
        "avg_tokens": round(sum(r["input_tokens"] + r["output_tokens"] for r in results) / n) if n else 0,
    }
    print("\n" + "  ".join(f"{k}={v}" for k, v in summary.items()))

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    path = RESULTS_DIR / f"{summary['agent']}_{stamp}.json"
    path.write_text(json.dumps({"summary": summary, "results": results}, indent=2) + "\n", encoding="utf-8")
    print(f"Results: {path}")


if __name__ == "__main__":
    main()
