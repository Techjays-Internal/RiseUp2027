"""Spike 2: LangGraph via langchain.agents.create_agent. Usage: python -m spikes.langgraph.run <case.json> [--approve|--deny]

Tools are adapted generically from our registry. issue_refund calls interrupt() when the refund
needs approval; the graph checkpoints to SQLite and resumes with Command(resume=decision), and the
decision is handed to our approver hook so issue_refund records it exactly as the raw loop does.
"""

import json
import threading
import time
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from langchain.agents import create_agent
from langchain.tools import ToolRuntime
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.tools import StructuredTool
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command, interrupt

from spikes.common import RUNS, Run, finish, logging_http_client, parse_args, refund_needs_approval, start_run
from support_resolver.agent.prompt import SYSTEM_PROMPT, user_message
from support_resolver.config import load_settings
from support_resolver.tools import REGISTRY, ToolContext, call_tool


@dataclass
class Deps:
    ctx: ToolContext


# ToolNode runs parallel tool calls in threads; one shared SQLite connection gave wrong
# results under concurrency ("order not found" for an order that exists), so serialise.
_DB_LOCK = threading.Lock()


def adapt(name: str) -> StructuredTool:
    t = REGISTRY[name]

    def invoke(runtime: ToolRuntime[Deps], **args: Any) -> str:
        ctx = runtime.context.ctx
        if name == "issue_refund" and refund_needs_approval(ctx, args):
            decision = interrupt({"action": "refund", **args})  # pauses here; resume value comes back
            ctx.approver = lambda req, d=decision: d
        with _DB_LOCK:
            return json.dumps(call_tool(name, args, ctx), default=str)

    return StructuredTool.from_function(func=invoke, name=t.name, description=t.description,
                                        args_schema=t.parameters, return_direct=(name == "send_reply"))


class TraceCallbacks(BaseCallbackHandler):
    """Writes the same JSONL events as loop_raw via langchain callbacks."""

    def __init__(self, run: Run):
        self.run, self.step, self._t = run, 0, {}

    def on_chat_model_start(self, serialized, messages, *, run_id: UUID, **kw):
        self._t[run_id] = time.perf_counter()

    def on_llm_end(self, response, *, run_id: UUID, **kw):
        self.step += 1
        msg = response.generations[0][0].message
        u = getattr(msg, "usage_metadata", None) or {}
        self.run.tracer.event("model_call", step=self.step,
                              latency_ms=round((time.perf_counter() - self._t.pop(run_id)) * 1000),
                              prompt_tokens=u.get("input_tokens", 0), completion_tokens=u.get("output_tokens", 0),
                              usage_present=bool(u),
                              tool_calls=[{"name": c["name"], "arguments": c["args"]} for c in msg.tool_calls])

    def on_tool_start(self, serialized, input_str, *, run_id: UUID, inputs=None, **kw):
        self._t[run_id] = (time.perf_counter(), serialized.get("name"), inputs or input_str)

    def on_tool_end(self, output, *, run_id: UUID, **kw):
        t0, name, args = self._t.pop(run_id)
        content = getattr(output, "content", output)
        self.run.tracer.event("tool_call", step=self.step, name=name, args=args,
                              result=json.loads(content) if isinstance(content, str) else content,
                              latency_ms=round((time.perf_counter() - t0) * 1000))

    def on_tool_error(self, error, *, run_id: UUID, **kw):
        t0, name, args = self._t.pop(run_id, (time.perf_counter(), "?", None))
        self.run.tracer.event("tool_interrupt" if type(error).__name__ == "GraphInterrupt" else "tool_error",
                              name=name, args=args, error=repr(error)[:300])


def main() -> None:
    a = parse_args()
    settings = load_settings()
    run = start_run("langgraph", a.case, a.decision)
    model = ChatOpenAI(model=settings.model, base_url=settings.base_url, api_key=settings.api_key,
                       max_retries=0, timeout=150, http_client=logging_http_client("langgraph", async_=False))
    with SqliteSaver.from_conn_string(str(RUNS / f"{run.run_id}.ckpt.db")) as saver:
        agent = create_agent(model, tools=[adapt(n) for n in REGISTRY], system_prompt=SYSTEM_PROMPT,
                             context_schema=Deps, checkpointer=saver)
        deps = Deps(run.ctx)
        config = {"configurable": {"thread_id": run.run_id}, "recursion_limit": 25,
                  "callbacks": [TraceCallbacks(run)]}
        out = agent.invoke({"messages": [{"role": "user", "content": user_message(run.ticket)}]},
                           config=config, context=deps)
        paused = 0
        while out.get("__interrupt__"):
            paused += 1
            for intr in out["__interrupt__"]:
                run.tracer.event("approval_pause", value=intr.value)
            if a.decision is None:
                run.ctx.actions.append({"type": "pending_approval"})
                finish(run, "pending_approval", paused=paused)
                return
            out = agent.invoke(Command(resume=a.decision), config=config, context=deps)
    finish(run, "final" if any(x["type"] == "reply" for x in run.ctx.actions) else "no_reply", paused=paused)


if __name__ == "__main__":
    main()
