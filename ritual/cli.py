"""Command line for the two rituals, feedback, and stats.

  python3 -m ritual morning --input evals/fixtures/morning_01.json
  python3 -m ritual morning --input my_day.json --llm
  python3 -m ritual friday  --input evals/fixtures/friday_01.json
  python3 -m ritual feedback --run-id abc123 --item A-101 --verdict dismissed --reason "already handled"
  python3 -m ritual stats
"""
import argparse
import json
import time
from datetime import date
from pathlib import Path

from . import core, llm, telemetry

ROOT = Path(__file__).resolve().parent.parent
PROMPTS = ROOT / "prompts"
PROMPT_VERSION = "v0.1"  # bump on every prompt edit; evals and telemetry are keyed on it


def run(ritual, data, use_llm=False):
    """Return (output, meta). Rules baseline unless use_llm. LLM errors are raised, not hidden."""
    today = date.fromisoformat(data["today"])
    if ritual == "morning":
        todays = [m for m in data["meetings"] if m["date"] == data["today"]]
        out = {
            "calendar": core.rank_calendar(todays, data["initiatives"]),
            "open_loops": core.find_open_loops(data["meetings"], today, lookback_days=1),
        }
        prompt = PROMPTS / "morning.md"
    elif ritual == "friday":
        loops = core.find_open_loops(data["meetings"], today, lookback_days=7)
        scored = core.score_initiatives(data["initiatives"], loops, today)
        out = {"priorities": scored[:3], "open_loops": loops}
        prompt = PROMPTS / "friday.md"
    else:
        raise ValueError(f"unknown ritual: {ritual}")

    if use_llm:
        out, meta = llm.call_json(prompt, data)
        meta["mode"] = "llm"
    else:
        meta = {"mode": "baseline"}
    return out, meta


def execute(ritual, data, use_llm=False, log=True):
    """Run a ritual; record it in telemetry when log is true. Shared by the CLI and the web tester."""
    t0 = time.monotonic()
    out, meta = run(ritual, data, use_llm=use_llm)
    if not log:
        return out, meta, None
    run_id = telemetry.new_run_id()
    telemetry.log_run({
        "run_id": run_id,
        "ritual": ritual,
        "prompt_version": PROMPT_VERSION,
        "mode": meta["mode"],
        "today": data["today"],
        "latency_ms": round((time.monotonic() - t0) * 1000),
        "n_loops": len(out.get("open_loops", [])),
        "model": meta.get("model"),
        "input_tokens": meta.get("input_tokens"),
        "output_tokens": meta.get("output_tokens"),
    })
    return out, meta, run_id


def render(ritual, data, out, run_id, mode):
    lines = [f"{ritual.capitalize()} ritual · {data['today']} · mode={mode} · run={run_id}"]
    if ritual == "morning":
        lines.append("\nCALENDAR (ranked by what it moves)")
        for i, m in enumerate(out.get("calendar", []), 1):
            prep = m.get("prep", "")
            lines.append(f"  {i}. {m['title']} [{m.get('priority', '?')}] {prep}".rstrip())
        lines.append("\nOPEN LOOPS FROM YESTERDAY")
        for loop in out.get("open_loops", []):
            owner = loop.get("owner") or ", ".join(loop.get("attendees", []))
            aid = loop.get("action_id") or "untagged"
            lines.append(f"  - [{aid}] {loop['text']} ({owner}) <- {loop['source_meeting']}")
    else:
        lines.append("\nTOP 3 FOR NEXT WEEK")
        for i, p in enumerate(out.get("priorities", []), 1):
            lines.append(f"  {i}. {p['name']} · {p.get('why', '')}")
        lines.append("\nLOOPS CARRIED INTO NEXT WEEK")
        for loop in out.get("open_loops", []):
            lines.append(f"  - [{loop.get('action_id') or 'untagged'}] {loop['text']}")
    lines.append(f"\nGive feedback: python3 -m ritual feedback --run-id {run_id} --item <id> --verdict accepted|edited|dismissed")
    return "\n".join(lines)


def main(argv=None):
    p = argparse.ArgumentParser(prog="ritual")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("morning", "friday"):
        s = sub.add_parser(name)
        s.add_argument("--input", required=True, help="JSON day file (or an eval fixture)")
        s.add_argument("--llm", action="store_true", help="use the LLM layer (needs ANTHROPIC_API_KEY)")
    fb = sub.add_parser("feedback")
    fb.add_argument("--run-id", required=True)
    fb.add_argument("--item", required=True)
    fb.add_argument("--verdict", required=True, choices=["accepted", "edited", "dismissed"])
    fb.add_argument("--reason", default="")
    sub.add_parser("stats")
    a = p.parse_args(argv)

    if a.cmd == "stats":
        print(json.dumps(telemetry.summarize(), indent=2))
        return 0
    if a.cmd == "feedback":
        telemetry.log_feedback(a.run_id, a.item, a.verdict, a.reason)
        print("logged")
        return 0

    raw = json.loads(Path(a.input).read_text(encoding="utf-8"))
    data = raw.get("input", raw)  # accept eval fixtures as well as plain day files
    out, meta, run_id = execute(a.cmd, data, use_llm=a.llm)
    print(render(a.cmd, data, out, run_id, meta["mode"]))
    return 0
