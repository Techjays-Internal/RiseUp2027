r"""Framework spike #3 (closes the Week 1 gap "CrewAI ruled out from docs only"):
our loop + ONE tool in CrewAI, the same job as spikes/pydantic_ai_spike.py.

CrewAI needs its own virtual environment: its dependencies (lancedb, qdrant,
opentelemetry, openai, ...) are large and must not touch the app's .venv.

Setup once (Windows, from the project folder):
  py -3.13 -m venv .venv-crewai
  .venv-crewai\Scripts\python -m pip install "crewai[anthropic]" sqlalchemy pydantic-settings bcrypt
Run:
  .venv-crewai\Scripts\python -m spikes.crewai_spike --user arjun "Which of my courses are overdue?"
"""
import os

os.environ.setdefault("CREWAI_TELEMETRY_OPT_OUT", "true")  # no usage data sent to CrewAI
os.environ.setdefault("OTEL_SDK_DISABLED", "true")
os.environ.setdefault("CREWAI_TRACING_ENABLED", "false")  # else CrewAI asks "View trace? [y/N]" and blocks 20 s

import argparse  # noqa: E402
import json  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402
from datetime import datetime  # noqa: E402
from pathlib import Path  # noqa: E402

from crewai import LLM, Agent, Crew, Task  # noqa: E402
from crewai.tools import BaseTool  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.db.models import Employee  # noqa: E402
from app.db.seed import ensure_seeded  # noqa: E402
from app.db.session import session_scope  # noqa: E402
from app.security.auth import CurrentUser, authenticate  # noqa: E402
from app.security.rbac import PermissionDenied  # noqa: E402
from app.services import employees, training  # noqa: E402
from app.services.errors import ServiceError  # noqa: E402

TRACE_DIR = Path(__file__).resolve().parent.parent / "traces"
MAX_STEPS = 6


class StatusArgs(BaseModel):
    employee: str = Field("", description="Employee name or code, e.g. 'Arjun' or 'E004'. "
                                          "Empty = the logged-in user's own training.")


class TrainingStatusTool(BaseTool):
    """CrewAI tools are classes. The logged-in user is stored on the tool by OUR code,
    so the LLM cannot change who it acts as (same rule as the main app)."""
    name: str = "get_training_status"
    description: str = "Get an employee's courses grouped as completed, pending, overdue and pending approval."
    args_schema: type[BaseModel] = StatusArgs
    actor: CurrentUser
    calls: list = []

    def _run(self, employee: str = "") -> str:
        t = time.perf_counter()
        try:
            with session_scope() as s:
                if employee.strip():
                    emp = employees.get_employee(s, self.actor, employee)
                elif self.actor.employee_id is not None:
                    emp = s.get(Employee, self.actor.employee_id)
                else:
                    return "ERROR: the logged-in user has no employee profile."
                out = json.dumps(training.training_status(s, self.actor, emp), default=str)
        except PermissionDenied as e:
            out = f"ERROR (not authorized): {e}"
        except ServiceError as e:
            out = f"ERROR: {e}"
        self.calls.append({"type": "tool_call", "name": self.name, "args": {"employee": employee},
                           "latency_ms": round((time.perf_counter() - t) * 1000), "result": out[:300]})
        return out


def run(actor: CurrentUser, question: str, max_steps: int = MAX_STEPS) -> dict:
    s = get_settings()
    llm = LLM(model=f"anthropic/{s.llm_model}", api_key=s.anthropic_api_key, max_tokens=4000)
    tool = TrainingStatusTool(actor=actor, calls=[])
    agent = Agent(
        role="TechJays Training Assistant",
        goal="Answer questions about employee training using the tool. Never invent courses or statuses.",
        backstory=f"Logged-in user: {actor.display_name} ({actor.role.value}). If the tool returns an "
                  "ERROR, explain it plainly. Keep answers short.",
        tools=[tool], llm=llm, max_iter=max_steps, allow_delegation=False, verbose=False,
    )
    # CrewAI always wants a Task with an expected output, even for one chat question.
    task = Task(description=question, expected_output="A short, direct answer for the user.", agent=agent)
    t0 = time.perf_counter()
    result = Crew(agents=[agent], tasks=[task], verbose=False).kickoff()
    usage = getattr(result, "token_usage", None)
    return {"answer": str(result.raw), "steps": tool.calls,
            "usage": {"latency_ms": round((time.perf_counter() - t0) * 1000),
                      "model_calls": getattr(usage, "successful_requests", None),
                      "input_tokens": getattr(usage, "prompt_tokens", None),
                      "output_tokens": getattr(usage, "completion_tokens", None)}}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="CrewAI spike (one tool)")
    p.add_argument("--user", required=True)
    p.add_argument("--password", default="Demo@123")
    p.add_argument("question", nargs="+")
    a = p.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ensure_seeded()
    with session_scope() as s:
        actor = authenticate(s, a.user, a.password)
    if not actor:
        print("Login failed: wrong username or password.")
        return 1
    question = " ".join(a.question)
    r = run(actor, question)
    for i, st in enumerate(r["steps"], 1):
        print(f"  {i}. TOOL  {st['name']}({st['args']})  {st['latency_ms']} ms => {st['result'][:120]}")
    print(f"TOTAL {r['usage']}")
    TRACE_DIR.mkdir(exist_ok=True)
    path = TRACE_DIR / f"{datetime.now():%Y%m%d-%H%M%S}-crewai-spike.json"
    path.write_text(json.dumps({"runner": "crewai_spike", "user": a.user, "input": question, **r},
                               indent=2, default=str, ensure_ascii=False), encoding="utf-8")
    print(f"Trace saved: {path.name}\n\n🤖 {r['answer']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
