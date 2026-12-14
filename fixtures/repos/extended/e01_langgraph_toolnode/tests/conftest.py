import sys
import types


def _mod(name):
    m = types.ModuleType(name)
    sys.modules[name] = m
    return m


lc_tools = _mod("langchain_core.tools")
_mod("langchain_core").tools = lc_tools
lc_tools.tool = lambda fn: fn


class ChatAnthropic:
    def __init__(self, **kwargs):
        self.kwargs = kwargs

    def bind_tools(self, tools):
        self.tools = tools
        return self


_mod("langchain_anthropic").ChatAnthropic = ChatAnthropic

_mod("langgraph")
_mod("langgraph.checkpoint")
_mod("langgraph.checkpoint.memory").MemorySaver = object
graph = _mod("langgraph.graph")
graph.StateGraph = object
graph.START = "__start__"
graph.END = "__end__"
_mod("langgraph.graph.message").add_messages = lambda a, b: a + b
prebuilt = _mod("langgraph.prebuilt")
prebuilt.ToolNode = object
prebuilt.tools_condition = lambda state: "__end__"
