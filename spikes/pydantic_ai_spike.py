"""Framework spike: the per-project judge step rebuilt in Pydantic AI, compared with LangGraph.

Time-boxed spike, not part of the agent. Runs in its own venv so the agent's dependencies
are untouched:
    python -m venv .spike-venv && .spike-venv\\Scripts\\pip install pydantic-ai-slim[openai] python-dotenv
    .spike-venv\\Scripts\\python spikes\\pydantic_ai_spike.py

Same task, same tools, same model, same parsed notice as the LangGraph demo run, so only the
framework differs. Two projects with opposite expected answers:
    food-app     -> AFFECTED      (sends rupees where /v2/payments needs integer paise)
    booking-app  -> NOT_AFFECTED  (/v1/charges appears only in a comment)
"""

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pydantic import BaseModel  # noqa: E402
from pydantic_ai import Agent, UsageLimits  # noqa: E402
from pydantic_ai.models.openai import OpenAIChatModel  # noqa: E402
from pydantic_ai.providers.openai import OpenAIProvider  # noqa: E402

from cia import config  # noqa: E402
from cia.prompts import SECURITY_RULES, VERDICT_RUBRIC  # noqa: E402
from cia.schemas import Evidence, Severity, Status  # noqa: E402
from cia.tools import call_tool  # noqa: E402

DEMO_TRACE = ROOT / "traces" / "20261204-121626-17e1dc-graph.json"
EXPECTED = {"food-app": "AFFECTED", "booking-app": "NOT_AFFECTED"}


class JudgeOutput(BaseModel):
    status: Status
    severity: Severity
    reason: str
    evidence: list[Evidence] = []
    recommended_fix: str | None = ""


model = OpenAIChatModel(config.LLM_MODEL,
                        provider=OpenAIProvider(base_url=config.LLM_BASE_URL, api_key=config.LLM_API_KEY))
agent = Agent(
    model,
    output_type=JudgeOutput,
    instructions=("You judge whether ONE software project is affected by an external change. "
                  "Use the tools to look at the code before deciding.\n"
                  + SECURITY_RULES + "\n" + VERDICT_RUBRIC),
    retries=1,
)


@agent.tool_plain
def search_code(project: str, text: str) -> str:
    """Case-insensitive literal search in one project. Returns file, line and text of each hit."""
    return json.dumps(call_tool("search_code", {"project": project, "text": text}))


@agent.tool_plain
def read_file(project: str, path: str) -> str:
    """Read a file from the project, with line numbers."""
    return json.dumps(call_tool("read_file", {"project": project, "path": path}))


@agent.tool_plain
def read_dependencies(project: str) -> str:
    """Dependencies and versions from requirements.txt / package.json."""
    return json.dumps(call_tool("read_dependencies", {"project": project}))


def langgraph_numbers(trace: dict, project: str) -> dict:
    events = [e for e in trace["events"] if e["node"] == f"judge:{project}" and e["type"] == "llm"]
    return {"model_calls": len(events),
            "tokens": sum(e["tokens_in"] + e["tokens_out"] for e in events),
            "seconds": round(sum(e["latency_ms"] for e in events) / 1000, 1)}


def main() -> int:
    trace = json.loads(DEMO_TRACE.read_text(encoding="utf-8"))
    notice = {k: v for k, v in trace["result"]["notice"].items() if k != "suspicious_instructions"}
    langgraph_verdicts = {v["project"]: v["status"] for v in trace["result"]["verdicts"]}
    rows = []
    for project, expected in EXPECTED.items():
        files = next(p["files"] for p in call_tool("list_projects", {})["data"] if p["name"] == project)
        prompt = (f"Change (already parsed, structured):\n{json.dumps(notice, indent=1)}\n\n"
                  f"Project to judge: {project}. Files: {files}")
        t0 = time.time()
        try:
            limits = UsageLimits(request_limit=8, total_tokens_limit=60_000)
            result = agent.run_sync(prompt, usage_limits=limits)
            out, usage, err = result.output, result.usage, None
        except Exception as exc:  # record the failure, it is a spike finding
            out, usage, err = None, None, f"{type(exc).__name__}: {exc}"
        rows.append({
            "project": project, "expected": expected,
            "pydantic_ai": {
                "status": out.status if out else None,
                "correct": bool(out and out.status == expected),
                "model_calls": usage.requests if usage else None,
                "tokens": (usage.input_tokens + usage.output_tokens) if usage else None,
                "seconds": round(time.time() - t0, 1),
                "reason": out.reason if out else None,
                "error": err,
            },
            "langgraph": {"status": langgraph_verdicts.get(project),
                          "correct": langgraph_verdicts.get(project) == expected,
                          **langgraph_numbers(trace, project)},
        })
        print(json.dumps(rows[-1], indent=1))
    out_file = ROOT / "spikes" / "pydantic_ai_spike_result.json"
    out_file.write_text(json.dumps(rows, indent=1), encoding="utf-8")
    print(f"saved {out_file}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
