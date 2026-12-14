r"""Framework spike #2 (Week 1, Wednesday task): our loop + ONE tool in PydanticAI.

Same job as raw_loop/agent.py and our LangGraph agent, so the three can be
compared fairly in DECISIONS.md. Time-boxed spike, not used by the app.

What PydanticAI does for us here (compare with raw_loop/agent.py):
  - the tool's JSON schema comes from the Python type hints + docstring
  - the loop (model -> tool -> model ...) runs inside agent.run_sync()
  - the logged-in user is passed as typed `deps`, so the LLM cannot change it
  - UsageLimits(request_limit=...) is the max-steps guard
What it does NOT give us out of the box (we needed it, LangGraph has it):
  - pausing a run in the middle of a tool for a human "Confirm" click and
    resuming later (LangGraph interrupt()/Command(resume=...))

Run (Windows, from the project folder; needs ANTHROPIC_API_KEY in .env):
  .venv\Scripts\python -m spikes.pydantic_ai_spike --user arjun "Which of my courses are overdue?"
"""
import argparse
import json
import sys
import time
from datetime import datetime

from pydantic_ai import Agent, RunContext
from pydantic_ai.messages import ModelResponse, ToolCallPart, ToolReturnPart
from pydantic_ai.usage import UsageLimitExceeded, UsageLimits

from app.agent.trace import TRACE_DIR
from app.config import get_settings
from app.db.models import Employee
from app.db.seed import ensure_seeded
from app.db.session import session_scope
from app.security.auth import CurrentUser, authenticate
from app.security.rbac import PermissionDenied
from app.services import employees, training
from app.services.errors import ServiceError

MAX_STEPS = 6

agent = Agent(
    deps_type=CurrentUser,
    instructions="You are the TechJays Training Assistant. Answer questions about employee training "
                 "using the tool. Never invent courses or statuses. If the tool returns an ERROR, explain "
                 "it plainly. Keep answers short.",
    defer_model_check=True,  # the model is chosen at run time from .env
)


@agent.instructions
def who_is_logged_in(ctx: RunContext[CurrentUser]) -> str:
    return f"Logged-in user: {ctx.deps.display_name} ({ctx.deps.role.value})."


@agent.tool
def get_training_status(ctx: RunContext[CurrentUser], employee: str = "") -> str:
    """Get an employee's courses grouped as completed, pending, overdue and pending approval.

    Args:
        employee: Employee name or code, e.g. 'Arjun' or 'E004'. Leave empty for the logged-in user.
    """
    actor = ctx.deps
    try:
        with session_scope() as s:
            if employee.strip():
                emp = employees.get_employee(s, actor, employee)
            elif actor.employee_id is not None:
                emp = s.get(Employee, actor.employee_id)
            else:
                return "ERROR: the logged-in user has no employee profile."
            return json.dumps(training.training_status(s, actor, emp), default=str)
    except PermissionDenied as e:
        return f"ERROR (not authorized): {e}"
    except ServiceError as e:
        return f"ERROR: {e}"


def run(actor: CurrentUser, question: str, model=None, max_steps: int = MAX_STEPS) -> dict:
    """Run the spike agent once. Returns answer + a step trace built from the message history."""
    if model is None:  # PydanticAI does not read our .env itself: pass the key explicitly
        from pydantic_ai.models.anthropic import AnthropicModel
        from pydantic_ai.providers.anthropic import AnthropicProvider
        s = get_settings()
        model = AnthropicModel(s.llm_model, provider=AnthropicProvider(api_key=s.anthropic_api_key))
    t0 = time.perf_counter()
    try:
        result = agent.run_sync(question, deps=actor, model=model,
                                usage_limits=UsageLimits(request_limit=max_steps))
    except UsageLimitExceeded as e:
        return {"answer": f"Stopped: {e}", "stopped_by": "max_steps", "steps": [], "usage": {}}
    steps = []
    for msg in result.all_messages():
        if isinstance(msg, ModelResponse):
            calls = [p.tool_name for p in msg.parts if isinstance(p, ToolCallPart)]
            steps.append({"type": "model_call", "input_tokens": msg.usage.input_tokens,
                          "output_tokens": msg.usage.output_tokens, "tool_calls": calls})
        else:
            for p in msg.parts:
                if isinstance(p, ToolReturnPart):
                    steps.append({"type": "tool_call", "name": p.tool_name, "result": str(p.content)[:300]})
    u = result.usage
    return {"answer": result.output, "stopped_by": "end_turn", "steps": steps,
            "usage": {"model_calls": u.requests, "input_tokens": u.input_tokens, "output_tokens": u.output_tokens,
                      "latency_ms": round((time.perf_counter() - t0) * 1000)}}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="PydanticAI spike (one tool)")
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
        if st["type"] == "model_call":
            print(f"  {i}. MODEL in={st['input_tokens']} out={st['output_tokens']} -> "
                  f"{', '.join(st['tool_calls']) or 'answer'}")
        else:
            print(f"  {i}. TOOL  {st['name']} => {st['result'][:120]}")
    print(f"TOTAL {r['usage']}")
    TRACE_DIR.mkdir(exist_ok=True)
    path = TRACE_DIR / f"{datetime.now():%Y%m%d-%H%M%S}-pydantic-ai-spike.json"
    path.write_text(json.dumps({"runner": "pydantic_ai_spike", "user": a.user, "input": question, **r},
                               indent=2, default=str, ensure_ascii=False), encoding="utf-8")
    print(f"Trace saved: {path.name}\n\n🤖 {r['answer']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
