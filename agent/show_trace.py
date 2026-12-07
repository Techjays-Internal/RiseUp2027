"""
show_trace.py: prints one agent run's trace as a readable timeline (for demos and debugging).

Each line = one thing that happened: a model call (how long Claude thought, tokens used,
estimated cost, what it decided) or a tool call (which tool, input, ok/error, how long it took).
Cost is the API list-price estimate from pricing.py; older traces without it are priced here.

RUN
    python agent/show_trace.py                      # the most recent run
    python agent/show_trace.py traces/<file>.jsonl  # a specific run
"""
import json
import sys
from pathlib import Path

from pricing import USD_TO_INR, cost_usd

TRACE_DIR = Path(__file__).resolve().parent.parent / "traces"


def secs(v):
    """Latency as seconds (older traces stored it as text like '0:00:04.03')."""
    if isinstance(v, str):
        h, m, s = v.split(":")
        return int(h) * 3600 + int(m) * 60 + float(s)
    return v or 0.0


def main():
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else max(TRACE_DIR.glob("*.jsonl"),
                                                           key=lambda p: p.stat().st_mtime)
    events = [json.loads(line) for line in open(path, encoding="utf-8")]
    print(f"Trace: {path.name}\n")
    model_s = tool_s = cost = 0.0
    model = None
    for e in events:
        kind = e["event"]
        if kind == "run_start":
            model = e.get("model")
            print(f"QUESTION  {e['question']}   (model: {model})\n")
        elif kind == "model_call":
            s = secs(e.get("latency_s"))
            model_s += s
            u = e.get("usage", {})
            step_cost = e.get("cost_usd")
            if step_cost is None:                       # trace from before Week 2
                step_cost = cost_usd(model, u.get("prompt_tokens"), u.get("completion_tokens"))
            cost += step_cost
            asked = ", ".join(t["name"] for t in e.get("tool_calls", [])) or "FINAL ANSWER"
            print(f"step {e['step']}  CLAUDE   {s:5.1f}s  {u.get('total_tokens', 0):>6} tok  "
                  f"${step_cost:.4f}  -> {asked}")
        elif kind == "tool_call":
            s = secs(e.get("latency_s"))
            tool_s += s
            args = e.get("arguments", {})
            shown = args.get("sql", args) if e["tool"] == "run_sql" else args
            status = f"ERROR: {e['error'][:70]}" if e.get("error") else "ok"
            print(f"        TOOL     {s:5.2f}s                    {e['tool']}({str(shown)[:70]}) -> {status}")
        elif kind == "tool_retry":
            print(f"        RETRY    framework rejected arguments for {e['tool']}; Claude asked again")
        elif kind == "run_end":
            print(f"\nRESULT    {e['status']} | {e['model_calls']} model calls, {e['tool_calls']} tool calls | "
                  f"{e['total_tokens']:,} tokens | {e['total_latency_s']}s total")
            print(f"COST      ${cost:.4f} estimated at API list price "
                  f"(≈ ₹{cost * USD_TO_INR:.2f}; via subAPI it costs nothing extra)")
            if model_s + tool_s:
                print(f"TIME      Claude {model_s:.1f}s ({100 * model_s / (model_s + tool_s):.0f}%)  ·  "
                      f"tools {tool_s:.2f}s")


if __name__ == "__main__":
    main()
