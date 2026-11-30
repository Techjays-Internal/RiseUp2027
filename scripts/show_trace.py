"""Pretty-print a trace file as a step-by-step timeline.

Run:  uv run python scripts/show_trace.py                 (latest trace)
      uv run python scripts/show_trace.py traces/<file>.jsonl
      uv run python scripts/show_trace.py --full             (also print tool results)
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from research_agent.tracing import TRACE_DIR, load_trace

args = [a for a in sys.argv[1:] if not a.startswith("--")]
full = "--full" in sys.argv

if args:
    path = Path(args[0])
else:
    traces = sorted(TRACE_DIR.glob("*.jsonl"))
    if not traces:
        sys.exit("No traces yet - run the agent first.")
    path = traces[-1]

events = load_trace(path)
print(f"Trace: {path}\n")

for e in events:
    kind = e["event"]
    if kind == "run_start":
        print(f"RUN START  model={e['model']}  settings={e['settings']}")
        print(f"QUESTION   {e['question']}\n")
    elif kind == "model_call":
        cost = f"${e['cost_usd']:.4f}" if e.get("cost_usd") is not None else "n/a"
        print(f"[step {e['step']}] MODEL  {e['latency_s']:.1f}s  in={e['input_tokens']} out={e['output_tokens']} "
              f"cost={cost}  stop={e['stop_reason']}")
        if e["text"]:
            print(f"           says: {e['text'][:200]!r}")
    elif kind == "tool_call":
        flag = "ERROR " if e["is_error"] else ""
        inp = {k: (f"<{len(v)} items>" if isinstance(v, list) else (v[:80] + "..." if isinstance(v, str) and len(v) > 80 else v))
               for k, v in e["input"].items()}
        print(f"[step {e['step']}] TOOL   {e['latency_s']:.1f}s  {flag}{e['tool']}({inp})")
        if full or e["is_error"]:
            print("           result: " + json.dumps(e["result"], ensure_ascii=False)[:600])
    elif kind == "run_end":
        cost = f"${e['cost_usd']:.4f}" if e.get("cost_usd") is not None else "n/a"
        print(f"\nRUN END    stop={e['stop_reason']}  steps={e['steps']}  tool_calls={e['tool_calls']} "
              f"(errors={e['tool_errors']})  pages={e['pages_read']}")
        print(f"           tokens in/out={e['input_tokens']}/{e['output_tokens']}  cost={cost}  "
              f"time={e['total_latency_s']:.1f}s")
        print(f"           report={e['report_path']}")
