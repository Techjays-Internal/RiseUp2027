"""Run the qualifier on one lead.

  uv run python -m qualifier.cli --agent deep --email riley.moreau@pioneergatecomponents.com \
      --message "We re-key every order into finance by hand and want it integrated this quarter. Can we talk?"
  uv run python -m qualifier.cli --agent raw --case gs-01      # run a golden-set case by id
  uv run python -m qualifier.cli --set v2 --case <id>          # a case from the 60-lead set (v3 = 120)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import config

GOLDEN = Path(__file__).resolve().parents[1] / "evals" / "golden_set.jsonl"
SETS = {"v1": GOLDEN, "v2": GOLDEN.with_name("golden_v2.jsonl"), "v3": GOLDEN.with_name("golden_v3.jsonl")}
AGENTS = ["raw", "deep", "pipeline", "openai", "adk"]  # raw loop, Deep Agents, fixed pipeline, OpenAI Agents SDK, Google ADK


def run_agent(agent: str, email: str, message: str, model: str | None = None, tools=None) -> dict:
    if agent == "raw":
        from .raw_loop import run
    elif agent == "deep":
        from .deep_agent import run
    elif agent == "pipeline":
        from .pipeline import run
    elif agent == "openai":
        from .openai_agent import run
    elif agent == "adk":
        from .adk_agent import run
    else:
        raise SystemExit(f"unknown agent {agent!r} (use {'|'.join(AGENTS)})")
    return run(email, message, model, tools=tools)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--agent", choices=AGENTS, default="openai")  # the chosen build (DECISIONS.md D9)
    p.add_argument("--email")
    p.add_argument("--message", default="")
    p.add_argument("--case", help="golden-set case id, e.g. gs-01")
    p.add_argument("--set", default="v1", help="dataset for --case: v1 (19 cases, default), v2 (60), v3 (120) or a .jsonl path")
    p.add_argument("--model", default=None, help=f"Anthropic model id (default {config.MODEL})")
    a = p.parse_args(argv)
    if a.case:
        path = SETS.get(a.set, Path(a.set))
        cases = {c["id"]: c for c in (json.loads(l) for l in path.read_text().splitlines() if l.strip())}
        if a.case not in cases:
            p.error(f"case {a.case!r} not in {path.name} (try --set v2 or v3)")
        c = cases[a.case]
        a.email, a.message = c["input"]["email"], c["input"]["message"]
    if not a.email:
        p.error("--email or --case is required")
    out = run_agent(a.agent, a.email, a.message, a.model)
    print(json.dumps(out["result"], indent=2))
    t = out["trace"]
    print(f"\nstatus={out['status']} steps={t['steps']} model_calls={t['model_calls']} tool_calls={t['tool_calls']} "
          f"tokens={t['input_tokens']}+{t['output_tokens']} cost=${t['cost_usd']} latency={t['latency_ms']}ms",
          file=sys.stderr)
    print(f"trace: {t['trace_file']}", file=sys.stderr)
    return 0 if out["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
