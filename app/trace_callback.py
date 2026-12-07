"""Turns LangGraph/LangChain callback events into spans on a Trace.

Attached to every agent run. It sees each graph node, LLM call and tool call (with
run_id / parent_run_id), keeps the interesting ones as spans (router, specialist agent,
LLM, tool) and folds LangGraph's internal plumbing into the nearest kept parent.
"""

import os
from typing import Any
from uuid import UUID

from langchain_core.callbacks import AsyncCallbackHandler
from langchain_core.messages import BaseMessage, ToolMessage
from langgraph.errors import GraphInterrupt

from app import harness
from app.tracing import Trace, _short, add_service_spans

LLM_SERVICE = {"anthropic": "Anthropic API", "openai": "OpenAI API"}.get(
    os.getenv("LLM_PROVIDER", "openai-compatible"), "subAPI (OpenAI-compatible)")

AGENT_NODES = {"discovery", "orders", "support", "general"}
# "handoff" and the specialists' "pre_model_hook" (the context builder) are not chain spans: they record their own
# harness spans with what they decided.


class TraceCallback(AsyncCallbackHandler):
    """Turns LangChain / LangGraph callback events into spans on one Trace."""

    def __init__(self, trace: Trace):
        self.trace = trace
        self.span_of: dict[UUID, str] = {}  # run_id -> span id we created
        self.parent_of: dict[UUID, UUID | None] = {}  # run_id -> parent run_id
        self.name_of: dict[UUID, str] = {}

    def _parent_span(self, parent_run_id: UUID | None) -> str:
        """Nearest ancestor run that became a span; otherwise the request span."""
        run = parent_run_id
        while run is not None:
            if run in self.span_of:
                return self.span_of[run]
            run = self.parent_of.get(run)
        return self.trace.root

    def _remember(self, run_id: UUID, parent_run_id: UUID | None, name: str) -> None:
        self.parent_of[run_id] = parent_run_id
        self.name_of[run_id] = name

    # ----- graph nodes -----

    async def on_chain_start(self, serialized: dict | None, inputs: Any, *, run_id: UUID,
                             parent_run_id: UUID | None = None, tags: list[str] | None = None,
                             metadata: dict | None = None, **kwargs: Any) -> None:
        name = kwargs.get("name") or (serialized or {}).get("name") or "chain"
        self._remember(run_id, parent_run_id, name)
        tags = tags or []
        if "harness" in tags:
            kind = "harness"
        elif "eval" in tags:
            kind = "eval"
        elif name == "planner":
            kind = "orchestrator"
        elif name in AGENT_NODES and self.name_of.get(parent_run_id) != name:
            kind = "agent"  # (the ReAct subgraph inside a node has the same name; fold it)
        else:
            return
        label = {"orchestrator": "Planner (plan + handoff)", "agent": f"{name.capitalize()} agent"}.get(kind, name)
        self.span_of[run_id] = self.trace.add_span(self._parent_span(parent_run_id), kind, label, agent=name)

    async def on_chain_end(self, outputs: Any, *, run_id: UUID, **kwargs: Any) -> None:
        span = self.span_of.get(run_id)
        if not span:
            return
        fields: dict[str, Any] = {}
        if isinstance(outputs, dict) and "plan" in outputs and self.name_of.get(run_id) == "planner":
            self.trace.intent = outputs.get("intent")
            route = " → ".join(s["agent"] for s in outputs["plan"])
            fields = {"output": f"plan: {route}", "routed_to": route}
        self.trace.end_span(span, **fields)

    async def on_chain_error(self, error: BaseException, *, run_id: UUID, **kwargs: Any) -> None:
        if span := self.span_of.get(run_id):
            if isinstance(error, GraphInterrupt):  # paused for the shopper's confirmation, not a failure
                self.trace.end_span(span, "ok", output="paused: waiting for the shopper's confirmation")
            else:
                self.trace.end_span(span, "error", error=_short(str(error)))

    # ----- LLM calls -----

    async def on_chat_model_start(self, serialized: dict | None, messages: list[list[BaseMessage]], *,
                                  run_id: UUID, parent_run_id: UUID | None = None,
                                  metadata: dict | None = None, **kwargs: Any) -> None:
        self._remember(run_id, parent_run_id, "llm")
        model = (metadata or {}).get("ls_model_name") or (kwargs.get("invocation_params") or {}).get("model", "llm")
        msgs = messages[0] if messages else []
        self.span_of[run_id] = self.trace.add_span(
            self._parent_span(parent_run_id), "llm", f"LLM · {model}", model=model,
            service=LLM_SERVICE,
            input=[{"role": m.type, "content": _short(m.content, 600)} for m in msgs[-4:]],
            message_count=len(msgs),
        )

    async def on_llm_end(self, response: Any, *, run_id: UUID, **kwargs: Any) -> None:
        span = self.span_of.get(run_id)
        if not span:
            return
        gen = response.generations[0][0] if response.generations and response.generations[0] else None
        msg = getattr(gen, "message", None)
        usage = getattr(msg, "usage_metadata", None) or {}
        tool_calls = [{"name": c["name"], "args": c["args"]} for c in getattr(msg, "tool_calls", None) or []]
        output = _short(getattr(msg, "content", None) or getattr(gen, "text", "") or "")
        cache = usage.get("input_token_details") or {}  # filled by providers with prompt caching
        tokens = {"input": usage.get("input_tokens", 0), "output": usage.get("output_tokens", 0),
                  "total": usage.get("total_tokens", 0),
                  "cache_read": cache.get("cache_read", 0) or 0, "cache_write": cache.get("cache_creation", 0) or 0}
        model = next((s.get("model", "") for s in self.trace.spans if s["id"] == span), "")
        self.trace.end_span(span, output=output, tool_calls=tool_calls or None, tokens=tokens,
                            cost=harness.record_llm(model, tokens))  # budget: tokens and estimated $ per call

    async def on_llm_error(self, error: BaseException, *, run_id: UUID, **kwargs: Any) -> None:
        if span := self.span_of.get(run_id):
            self.trace.end_span(span, "error", error=_short(str(error)))

    # ----- tools (each one is an MCP call) -----

    async def on_tool_start(self, serialized: dict | None, input_str: str, *, run_id: UUID,
                            parent_run_id: UUID | None = None, inputs: dict | None = None, **kwargs: Any) -> None:
        name = kwargs.get("name") or (serialized or {}).get("name") or "tool"
        self._remember(run_id, parent_run_id, name)
        self.span_of[run_id] = self.trace.add_span(self._parent_span(parent_run_id), "tool", name,
                                                   input=inputs if inputs is not None else _short(input_str))

    async def on_tool_end(self, output: Any, *, run_id: UUID, **kwargs: Any) -> None:
        span = self.span_of.get(run_id)
        if not span:
            return
        artifact = output.artifact if isinstance(output, ToolMessage) else None
        content = output.content if isinstance(output, ToolMessage) else output
        failed = isinstance(content, str) and content.startswith("ERROR:")
        self.trace.end_span(span, "error" if failed else "ok", output=_short(content))
        if isinstance(artifact, dict):
            add_service_spans(self.trace, span, artifact)

    async def on_tool_error(self, error: BaseException, *, run_id: UUID, **kwargs: Any) -> None:
        if span := self.span_of.get(run_id):
            if isinstance(error, GraphInterrupt):  # a write waiting for the shopper's yes
                self.trace.end_span(span, "ok", output="paused: waiting for the shopper's confirmation", paused=True)
            else:
                self.trace.end_span(span, "error", error=_short(str(error)))
