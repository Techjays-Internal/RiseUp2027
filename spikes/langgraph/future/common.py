"""Shared offline helpers for the F1-F10 probes: a stateless scripted chat model (script index = number of
AIMessages already in history, so it survives process restarts) and a tiny tool-loop graph builder."""
from __future__ import annotations
import json, sys, pathlib
from typing import Annotated, Any
from typing_extensions import TypedDict
from uuid import uuid4
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3]))  # repo root -> agent/, evals/
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages


class ScriptChat(BaseChatModel):
    script: list = []          # each item: (tool_name, args) or str (final text)
    in_tokens: int = 100
    stateful: bool = False     # True: index by call count (needed when history is trimmed)
    n_calls: int = 0           # per-instance counter, for tests
    @property
    def _llm_type(self): return "scripted"
    def bind_tools(self, tools, **kw): return self
    def _generate(self, messages, stop=None, run_manager=None, **kw):
        i = sum(isinstance(m, AIMessage) for m in messages)
        if self.stateful: i = self.n_calls
        self.n_calls += 1
        item = self.script[min(i, len(self.script) - 1)]
        if isinstance(item, str):
            ai = AIMessage(item, usage_metadata={"input_tokens": self.in_tokens, "output_tokens": 10, "total_tokens": self.in_tokens + 10})
        else:
            ai = AIMessage("", tool_calls=[{"id": uuid4().hex[:8], "name": item[0], "args": item[1]}],
                           usage_metadata={"input_tokens": self.in_tokens, "output_tokens": 10, "total_tokens": self.in_tokens + 10})
        return ChatResult(generations=[ChatGeneration(message=ai)])


class S(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]


def tool_loop(llm, tool_fns: dict, *, tool_node=None, pre_model=None, checkpointer=None, extra_nodes=()):
    """model -> tools -> model ... ; tool_fns: name -> callable(args)->str. Custom tool_node(state, config) optional."""
    def model(s, config):
        msgs = pre_model(s["messages"]) if pre_model else s["messages"]
        return {"messages": [llm.invoke(msgs, config)]}
    def tools(s, config):
        out = []
        for c in s["messages"][-1].tool_calls:
            out.append(ToolMessage(str(tool_fns[c["name"]](c["args"])), tool_call_id=c["id"], name=c["name"]))
        return {"messages": out}
    g = StateGraph(S)
    g.add_node("model", model); g.add_node("tools", tool_node or tools)
    g.add_edge(START, "model")
    g.add_conditional_edges("model", lambda s: "tools" if s["messages"][-1].tool_calls else END, ["tools", END])
    g.add_edge("tools", "model")
    return g.compile(checkpointer=checkpointer)
