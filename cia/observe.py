"""Summarise saved traces: what runs cost, how long they took, what failed and which guards
fired. Reads files only, so it costs no tokens:  python -m cia traces [--last N]"""

import json
from collections import Counter, defaultdict

from cia import config
from cia.tracing import cost_usd


def _load(last: int | None) -> list[dict]:
    files = sorted(config.TRACES_DIR.glob("*.json")) if config.TRACES_DIR.is_dir() else []
    runs = []
    for f in files[-last:] if last else files:
        try:
            runs.append(json.loads(f.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue  # a half-written or foreign file is skipped, not fatal
    return runs


def _p95(values: list[float]) -> float:
    s = sorted(values)
    return s[min(len(s) - 1, int(round(0.95 * (len(s) - 1))))] if s else 0.0


def summarise(last: int | None = None) -> dict:
    """Per-agent averages plus counts of errors and guards, from the saved traces."""
    by_agent: dict[str, list[dict]] = defaultdict(list)
    for run in _load(last):
        by_agent[run.get("agent", "?")].append(run)
    out = {}
    for agent, runs in sorted(by_agent.items()):
        calls, tokens, costs, secs, guards, errors = [], [], [], [], Counter(), Counter()
        for r in runs:
            llm = [e for e in r.get("events", []) if e.get("type") == "llm"]
            calls.append(len(llm))
            tokens.append(sum(e.get("tokens_in", 0) + e.get("tokens_out", 0) for e in llm))
            # older traces have no cost field: recompute it from tokens at the configured price
            costs.append(sum(e.get("cost_usd", cost_usd(e.get("tokens_in", 0), e.get("tokens_out", 0)))
                             for e in llm))
            secs.append(r.get("summary", {}).get("wall_time_s", 0))
            for e in r.get("events", []):
                # a guard "caught something" when it reports an error or flags text (injection screens)
                if e.get("type") == "guard" and (e.get("error") or e.get("output")):
                    guards[e.get("node", "?").split(":")[0]] += 1
                if e.get("type") in ("llm", "tool") and e.get("error"):
                    errors[e["type"]] += 1
        n = len(runs)
        out[agent] = {
            "runs": n,
            "avg_model_calls": round(sum(calls) / n, 1),
            "avg_tokens": round(sum(tokens) / n),
            "avg_cost_usd": round(sum(costs) / n, 4),
            "total_cost_usd": round(sum(costs), 2),
            "avg_seconds": round(sum(secs) / n, 1),
            "p95_seconds": _p95(secs),
            "runs_with_errors": sum(1 for r in runs if r.get("summary", {}).get("errors")),
            "model_errors": errors["llm"], "tool_errors": errors["tool"],
            "guards_fired": dict(guards.most_common()),
        }
    return out


def main(last: int | None = None) -> int:
    data = summarise(last)
    if not data:
        print(f"no traces found in {config.TRACES_DIR}. Run the agent first: python -m cia run <notice>")
        return 1
    print(f"traces in {config.TRACES_DIR}" + (f" (last {last})" if last else ""))
    print(f"{'agent':<9} {'runs':>5} {'calls':>6} {'tokens':>8} {'cost/run':>9} {'avg s':>6} {'p95 s':>6} "
          f"{'err runs':>8}")
    for agent, s in data.items():
        print(f"{agent:<9} {s['runs']:>5} {s['avg_model_calls']:>6} {s['avg_tokens']:>8} "
              f"{'$' + format(s['avg_cost_usd'], '.4f'):>9} {s['avg_seconds']:>6} "
              f"{s['p95_seconds']:>6} {s['runs_with_errors']:>8}")
    for agent, s in data.items():
        fired = ", ".join(f"{k} x{v}" for k, v in s["guards_fired"].items()) or "none"
        print(f"\n{agent}: model errors {s['model_errors']}, tool errors {s['tool_errors']}, "
              f"guards that caught something: {fired}")
    print("\ncost is an API-equivalent estimate (prices in .env); subAPI itself runs on a subscription")
    return 0
