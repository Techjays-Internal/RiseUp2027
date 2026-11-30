"""Print a run trace step by step.

    .venv/bin/python -m support_agent.show_trace runs/<run_id>.jsonl
"""
import json
import sys

from support_agent.emotion import Guidance, rules_summary


def show(path: str) -> None:
    for line in open(path):
        e = json.loads(line)
        ev, t = e["event"], e["turn"]
        if ev == "run_start":
            print(f"RUN {e['run_id']}  model={e['model']}  customer={e['customer_id']}  variant={e['variant']}")
        elif ev == "turn_start":
            print(f"\n[turn {t}] CUSTOMER: {e['customer_message']}")
        elif ev == "emotion":
            r, g = e["read"], e["guidance"]
            read = f"{r['emotion']}/{r['intensity']} tactics={r['pressure_tactics']} wants_human={r['wants_human']}" if r else "(skipped)"
            print(f"  emotion  {read}  -> {rules_summary(Guidance.model_validate(g))}")  # older traces' extra keys are ignored
        elif ev == "model_call":
            calls = ", ".join(c["tool"] for c in e["tool_calls"]) or "-"
            print(f"  model    {e['purpose']:<12} {e['latency_ms']:>6} ms  in={e['input_tokens']} out={e['output_tokens']}  tools: {calls}")
        elif ev == "tool_call":
            print(f"  tool     {e['tool']}({json.dumps(e['args'])}) -> {json.dumps(e['result'])[:160]}")
        elif ev == "approval":
            print(f"  approval {e['tool']} {json.dumps(e['args'])} -> {'APPROVED' if e['approved'] else 'DENIED'}")
        elif ev == "turn_end":
            print(f"  AGENT ({e['latency_ms']} ms): {e['reply']}")
        elif ev == "run_end":
            tt = e["totals"]
            print(f"\nTOTAL model_calls={tt['model_calls']} tool_calls={tt['tool_calls']} tokens in={tt['input_tokens']} out={tt['output_tokens']} model_ms={tt['model_ms']}")
            print(f"OUTCOME {json.dumps(e['outcome'])}")


if __name__ == "__main__":
    show(sys.argv[1])
