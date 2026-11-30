"""Thursday: the lead qualifier rebuilt on LangChain Deep Agents.

What Deep Agents gives us over raw_loop.py:
  * tool schemas generated from the Python functions' signatures/docstrings,
  * structured output (response_format=AgentSubmission) with validation + retry,
  * planning (write_todos), skills (progressive disclosure of the qualification rules),
    subagents with isolated context (outreach-writer),
  * LangGraph runtime: recursion limit, streaming, checkpointing, LangSmith tracing.

Run:  uv run python -m qualifier.cli --agent deep --email <email> --message "<text>"
"""

from __future__ import annotations

from typing import Any, Callable

from deepagents import create_deep_agent
from deepagents.backends.utils import create_file_data
from langgraph.errors import GraphRecursionError

from . import config, llm
from .finalize import capture_score, finalize
from .prompts import DEEP_SYSTEM_PROMPT, RULES, SKILL_NAME, user_message
from .schema import AgentSubmission
from .tools import TOOL_FUNCS
from .tracing import LangChainTraceHandler, Tracer

OUTREACH_WRITER = {
    "name": "outreach-writer",
    "description": "Writes the reply email for a lead. Give it the email type and guidance from score_lead, the contact's "
                   "first name, company, the need in their own words, any past project to mention and the assigned rep's name.",
    "system_prompt": "You write reply emails for Larkfield Digital, an IT services firm. Write exactly the email type you are "
                     "given and follow its guidance and word limit. Plain text. Use the lead's own words for their need. "
                     "Mention a past project only if you were given one. Never promise discounts, prices, contract terms "
                     "or delivery dates. Return only the email.",
    "tools": [],
}

SKILL_FILES = {f"/skills/{SKILL_NAME}/SKILL.md": RULES}


def build(model: Any = None, tools: dict[str, Callable] | None = None):
    model = model or config.MODEL
    if isinstance(model, str):
        model = llm.chat_model(model)  # subAPI by default, or the Anthropic API (config.LLM_BACKEND)
    tools = TOOL_FUNCS if tools is None else tools
    return create_deep_agent(
        model=model,
        tools=list(tools.values()),
        system_prompt=DEEP_SYSTEM_PROMPT,
        subagents=[OUTREACH_WRITER],
        skills=["/skills/"],
        response_format=AgentSubmission,
        name="lead-qualifier",
    )


def run(email: str, message: str, model: Any = None, *, tools: dict[str, Callable] | None = None,
        max_steps: int | None = None, tracer: Tracer | None = None) -> dict:
    model_name = model if isinstance(model, str) else (getattr(model, "model", None) or config.MODEL)
    tracer = tracer or Tracer("deep", str(model_name), meta={"email": email})
    tools, cap = capture_score(TOOL_FUNCS if tools is None else tools)  # score_lead's output is kept for finalize()
    agent = build(model, tools)
    max_steps = max_steps or config.MAX_STEPS
    files = {path: create_file_data(text) for path, text in SKILL_FILES.items()}
    cfg = {"callbacks": [LangChainTraceHandler(tracer)], "recursion_limit": max_steps * 4,
           "tags": ["rise-up", "lead-qualifier"], "metadata": {"email": email}}
    result, status = None, "no_submit"
    try:
        state = agent.invoke({"messages": [{"role": "user", "content": user_message(email, message)}], "files": files},
                             config=cfg)
        sr = state.get("structured_response")
        if sr is not None:
            submission = sr.model_dump() if hasattr(sr, "model_dump") else dict(sr)
            result, status = finalize(email, submission, cap)  # status is ok, or no_score if score_lead never ran
            if status != "ok":
                tracer.emit("error", where="finalize", error=status)
    except GraphRecursionError:
        status = "max_steps"
        tracer.emit("error", where="graph", error="recursion limit hit")
    except Exception as e:  # keep the eval runner alive; full error is in the trace
        status = "error"
        tracer.emit("error", where="agent", error=f"{type(e).__name__}: {e}")
    summary = tracer.end(status, output=result)
    return {"result": result, "status": status, "trace": summary}
