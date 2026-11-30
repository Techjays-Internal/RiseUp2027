"""Shared pieces used by both the raw loop and the LangGraph agent:
system prompt, reply parsing, guarded tool execution and the run trace."""

import json
import os
import re
import time
from datetime import date
from pathlib import Path

from agent.tools import TOOLS, run_tool

MAX_STEPS = 4
TYPES = {"BILL", "DEADLINE", "SCAM", "IGNORE"}
TRACES = Path(__file__).resolve().parent.parent / "traces"

PROMPTS = Path(__file__).resolve().parent.parent / "prompts"
PROMPT_VERSION = os.getenv("INBOXGUARD_PROMPT", "v2")


def load_system_prompt(version: str = PROMPT_VERSION) -> str:
    """Read prompts/system_<version>.md and fill in today's date and the tool list."""
    template = (PROMPTS / f"system_{version}.md").read_text(encoding="utf-8")
    tools = "\n".join("- " + d for _, d in TOOLS.values())
    return template.replace("<<TODAY>>", date.today().isoformat()).replace("<<TOOLS>>", tools)


SYSTEM = load_system_prompt()


def first_prompt(sender: str, text: str) -> str:
    return f"MESSAGE\nsender: {sender}\ntext: {text}"


def parse_reply(text: str) -> tuple[dict | None, str | None]:
    """Returns (parsed_json, error_feedback_for_model)."""
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        return None, "ERROR: your reply had no JSON object. Reply with JSON only."
    try:
        out = json.loads(match.group(0))
    except json.JSONDecodeError as exc:
        return None, f"ERROR: invalid JSON ({exc}). Reply with JSON only."
    if "final" in out and out["final"].get("type") not in TYPES:
        return None, f"ERROR: final.type must be one of {sorted(TYPES)}."
    if "final" not in out and not out.get("tool_calls"):
        return None, "ERROR: reply must contain either 'final' or a non-empty 'tool_calls' list."
    return out, None


def execute_tools(calls: list, trace: "Trace") -> str:
    """Run the model's tool calls with guardrails; returns the text fed back to the model."""
    results = []
    for call in calls:
        name, args = call.get("name"), call.get("args", {})
        start = time.perf_counter()
        # Guardrail: never save a reminder for a message whose link was flagged suspicious.
        if name == "add_reminder" and trace.saw_suspicious_link():
            result = {"ok": False, "error": "blocked by guardrail: a link in this message is suspicious"}
        else:
            result = run_tool(name, args)
        trace.add("tool_call", tool=name, args=args, result=result,
                  latency_s=round(time.perf_counter() - start, 4))
        results.append({"tool": name, "args": args, "result": result})
    return "TOOL RESULTS\n" + json.dumps(results, indent=1)


class Trace:
    """Step-by-step record of one run: model calls, tool calls, results, tokens, latency."""

    def __init__(self, engine: str, sender: str, text: str, live: bool = False):
        self.started = time.perf_counter()
        self.live = live
        self.data = {"engine": engine, "input": {"sender": sender, "text": text}, "steps": []}

    def add(self, kind: str, **fields):
        step = {"n": len(self.data["steps"]) + 1, "kind": kind, **fields}
        self.data["steps"].append(step)
        if self.live:
            self._print(step)

    @staticmethod
    def _print(step: dict):
        if step["kind"] == "model_call":
            reply = " ".join(step["reply"].split())
            print(f"  [{step['n']}] MODEL  {step['latency_s']:>5}s  in={step['input_tokens']} out={step['output_tokens']}"
                  f"\n        -> {reply[:150]}{'...' if len(reply) > 150 else ''}")
        else:
            res = step["result"]
            flag = res.get("verdict") or ("known" if res.get("known") else "unknown" if "known" in res else
                                          "saved" if res.get("ok") else res.get("error", ""))
            print(f"  [{step['n']}] TOOL   {step['tool']}({json.dumps(step['args'], ensure_ascii=False)})"
                  f"\n        -> {flag}  {'; '.join(res.get('signals', []))}")

    def saw_suspicious_link(self) -> bool:
        return any(s["kind"] == "tool_call" and s.get("result", {}).get("verdict") == "suspicious"
                   for s in self.data["steps"])

    def tools_used(self) -> list[str]:
        return [s["tool"] for s in self.data["steps"] if s["kind"] == "tool_call"]

    def finish(self, final: dict, run_id: str | None = None) -> dict:
        model_steps = [s for s in self.data["steps"] if s["kind"] == "model_call"]
        self.data["final"] = final
        self.data["totals"] = {
            "model_calls": len(model_steps),
            "tool_calls": len(self.tools_used()),
            "input_tokens": sum(s["input_tokens"] for s in model_steps),
            "output_tokens": sum(s["output_tokens"] for s in model_steps),
            "cost_usd_equivalent": round(sum(s["cost_usd_equivalent"] or 0 for s in model_steps), 5),
            "latency_s": round(time.perf_counter() - self.started, 2),
        }
        TRACES.mkdir(exist_ok=True)
        name = run_id or time.strftime("%Y%m%d-%H%M%S")
        path = TRACES / f"{self.data['engine']}-{name}.json"
        path.write_text(json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8")
        self.data["trace_file"] = str(path.relative_to(TRACES.parent))
        return self.data
