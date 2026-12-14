"""Replay a saved trace at wall-clock pace. No model calls, no network.

The demo risk is not that the agent fails, it is that a shared gateway rate
limits at the wrong moment in front of a room. This replays a real recorded
run - the same step sequence, the same tool arguments, the same tokens and
latencies - so the fallback shows genuine output rather than a slide of it.

    python src/replay.py --list
    python src/replay.py evals/example-traces/infeasible-raw-loop-S003.jsonl
    python src/replay.py <trace> --speed 4      # 4x faster than the real run
    python src/replay.py <trace> --budget 90    # fit the whole thing in 90s

Nothing here reads .env or opens a socket. It is safe to run on a locked-down
machine, on a plane, or while the gateway is down.
"""
import argparse, json, sys, time
from pathlib import Path

EXAMPLES = Path("evals/example-traces")
# ASCII only: a demo terminal on Windows is cp1252 and box-drawing
# characters crash the run at exactly the wrong moment.
RULE = "-" * 72


def _c(code, text):
    return f"\033[{code}m{text}\033[0m" if sys.stdout.isatty() else text


def load(path):
    lines = [json.loads(l) for l in Path(path).read_text(encoding="utf-8").splitlines() if l.strip()]
    return lines[0], lines[1:]


def pace(seconds, speed, cap=6.0):
    """Sleep for the real gap, scaled, and never long enough to lose the room."""
    time.sleep(min(max(seconds / speed, 0.0), cap))


def replay(path, speed, budget):
    header, events = load(path)
    model_calls = [e for e in events if e.get("kind") == "model_call"]
    tool_calls = [e for e in events if e.get("kind") == "tool_call"]

    # Latency is recorded per step by the raw loop and only in total by the
    # framework run; fall back to spreading the total evenly.
    total_ms = header["totals"]["latency_ms"]
    known = sum(e.get("latency_ms") or 0 for e in model_calls)
    filler = max(0, (total_ms - known) / max(1, sum(1 for e in model_calls
                                                    if not e.get("latency_ms"))))
    if budget:
        speed = max(speed, total_ms / 1000 / budget)

    # Older traces predate pricing. Show what is there; invent nothing.
    run_cost = header["totals"].get("cost_usd")
    money = f"  ${run_cost:.4f}" if run_cost is not None else ""

    print()
    print(_c("1;36", f"  REPLAY  {Path(path).name}"))
    print(f"  scenario {header['scenario']}  "
          f"{header.get('framework', 'raw loop')}  "
          f"{header['totals']['prompt_tokens']:,}+{header['totals']['completion_tokens']:,} tokens  "
          f"{total_ms/1000:.1f}s real{money}  ({speed:.1f}x)")
    print(_c("90", "  recorded run - no model calls are made by this script"))
    if run_cost is not None:
        basis = header.get("price_basis", {})
        print(_c("90", "  cost is notional: "
                       f"priced as {basis.get('priced_as', 'unknown')}, "
                       "no per-token billing on this gateway"))
    print(RULE)

    tools = iter(tool_calls)
    for e in model_calls:
        lat = e.get("latency_ms") or filler
        step = e["step"]
        print(f"\n{_c('1;33', f'  step {step}')}  {_c('90', 'calling model...')}", flush=True)
        pace(lat / 1000, speed)
        tok = ""
        if e.get("prompt_tokens") is not None:
            tok = f"  {e['prompt_tokens']:,} in / {e['completion_tokens']:,} out"
        if e.get("cost_usd") is not None:
            tok += "  " + _c("90", "$%.4f" % e["cost_usd"])
        print(f"           {_c('32', f'{lat/1000:.1f}s')}{tok}")

        if e["content"]:
            for line in e["content"].strip().splitlines()[:6]:
                print(f"           {line}")

        for name in e["tool_calls"]:
            ev = next((t for t in tools if t["tool"] == name), None)
            print(f"           {_c('1;35', '-> ' + name)}"
                  f"{_c('90', '  ' + str(ev['latency_ms']) + 'ms') if ev else ''}")
            if ev:
                args = ev["args_preview"]
                print(f"              {_c('90', 'args')}   {args[:150]}"
                      f"{'...' if len(args) > 150 else ''}")
                res = ev["result_preview"]
                hit = "feasible\": false" in res or "error" in res
                print(f"              {_c('90', 'result')} "
                      f"{_c('31' if hit else '32', res[:150])}"
                      f"{'...' if len(res) > 150 else ''}")
                pace(0.4, speed, cap=1.0)

    print()
    print(RULE)
    print(f"  {len(model_calls)} model calls, {len(tool_calls)} tool calls, "
          f"stop: {header.get('stop_reason', 'completed')}")
    print()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("trace", nargs="?")
    ap.add_argument("--speed", type=float, default=2.0)
    ap.add_argument("--budget", type=float, default=None,
                    help="seconds; compresses the run to fit")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()

    if a.list or not a.trace:
        print("\nSaved traces:\n")
        for f in sorted(EXAMPLES.glob("*.jsonl")):
            h, ev = load(f)
            steps = sum(1 for e in ev if e.get("kind") == "model_call")
            print(f"  {f}")
            print(f"      {h['scenario']}  {steps} model calls  "
                  f"{h['totals']['latency_ms']/1000:.0f}s\n")
        return
    replay(a.trace, a.speed, a.budget)


if __name__ == "__main__":
    main()
