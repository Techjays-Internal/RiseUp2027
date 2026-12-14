"""Print a run trace as a readable timeline.

Usage: support-resolver-trace <run_id | path/to/run.jsonl> [--runs-dir runs]
"""

import argparse
import json
from pathlib import Path


def _short(value, width: int = 90) -> str:
    s = value if isinstance(value, str) else json.dumps(value, default=str)
    s = " ".join(s.split())
    return s if len(s) <= width else s[: width - 3] + "..."


def format_event(e: dict) -> str:
    t, step = e["type"], e.get("step", "")
    if t == "run_start":
        if "chat_turn" in e:  # a web chat turn: the customer's message instead of a ticket
            line = f"START  model={e.get('model')}  from={e.get('customer')}  turn=\"{_short(e['chat_turn'], 60)}\""
        else:
            ticket = e.get("ticket", {})
            line = (f"START  model={e.get('model')}  from={ticket.get('from')}"
                    f"  subject={_short(ticket.get('subject', ''), 60)}")
        if e.get("resumed_from"):  # a resumed segment: name the segment it continues and the thread
            line += f"\nRESUME from={e['resumed_from']} thread={e.get('thread_id')}"
        return line
    if t == "model_call":
        calls = ", ".join(c["name"] for c in e.get("tool_calls") or []) or "(no tool call)"
        return (f"[{step:>2}] MODEL  {e.get('latency_ms', 0):>6} ms  in={e.get('prompt_tokens')} out={e.get('completion_tokens')}"
                f"  -> {calls}" + (f"  text={_short(e['content'], 60)}" if e.get("content") else ""))
    if t == "tool_call":
        return f"[{step:>2}] TOOL   {e.get('latency_ms', 0):>6} ms  {e.get('name')}({_short(e.get('args'), 50)}) = {_short(e.get('result'))}"
    if t == "run_end":
        tot = e.get("totals", {})
        cost = tot.get("cost_usd")
        cost_s = f"${cost:.4f}" if cost is not None else "n/a"
        return (f"END    outcome={e.get('outcome')}  stop={e.get('stop_reason')}  model_calls={tot.get('model_calls')}"
                f"  tool_calls={tot.get('tool_calls')}  tokens={tot.get('prompt_tokens')}+{tot.get('completion_tokens')}"
                f"  latency={tot.get('latency_ms')} ms  cost={cost_s}")
    return f"{t.upper()}  {_short({k: v for k, v in e.items() if k not in ('ts', 'type')})}"


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("run")
    p.add_argument("--runs-dir", default="runs")
    a = p.parse_args(argv)
    path = Path(a.run)
    if not path.exists():
        path = Path(a.runs_dir) / f"{a.run}.jsonl"
    for line in path.read_text().splitlines():
        print(format_event(json.loads(line)))


if __name__ == "__main__":
    main()
