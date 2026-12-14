"""Offline stubs: no SDK installs, no network, no API keys."""

import sys
import types


def _stub(name: str, **attrs) -> types.ModuleType:
    mod = types.ModuleType(name)
    mod.__dict__.update(attrs)
    sys.modules[name] = mod
    return mod


class _Tool:
    def __init__(self, fn):
        self.fn = fn
        self.name = fn.__name__
        self.__doc__ = fn.__doc__

    def invoke(self, args: dict):
        return self.fn(**args)

    def __call__(self, *a, **kw):
        return self.fn(*a, **kw)


class FakeChat:
    replies: list = []

    def __init__(self, **kwargs):
        self.kwargs = kwargs

    def bind_tools(self, tools):
        return self

    def invoke(self, messages):
        return FakeChat.replies.pop(0)


class _Graph:
    def __init__(self, state_type):
        self.nodes, self.edges, self.cond = {}, {}, {}

    def add_node(self, name, fn):
        self.nodes[name] = fn

    def add_edge(self, a, b):
        self.edges[a] = b

    def add_conditional_edges(self, a, fn, mapping):
        self.cond[a] = (fn, mapping)

    def compile(self, checkpointer=None):
        return self

    def invoke(self, state, config=None):
        assert config and config["configurable"]["thread_id"]
        node = self.edges["__start__"]
        state = dict(state)
        while node != "__end__":
            state.update(self.nodes[node](state))
            node = self.cond[node][1][self.cond[node][0](state)] if node in self.cond else self.edges[node]
        return state


_stub("langchain_core")
_stub("langchain_core.tools", tool=_Tool)
_stub("langchain_anthropic", ChatAnthropic=FakeChat)
_stub("langgraph")
_stub("langgraph.graph", StateGraph=_Graph, START="__start__", END="__end__")
_stub("langgraph.checkpoint")
_stub("langgraph.checkpoint.memory", MemorySaver=object)
_stub("httpx", post=None)
_stub("requests", post=None)
