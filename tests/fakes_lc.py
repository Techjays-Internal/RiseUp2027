"""A scripted LangChain chat model for the LangGraph agent tests: no network, deterministic."""

from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult

USAGE = {"input_tokens": 100, "output_tokens": 10, "total_tokens": 110}

Response = str | list[tuple[str, dict]] | Exception


class ScriptedChatModel(BaseChatModel):
    """Returns the scripted responses in order.

    A string becomes a plain AIMessage, a list of (name, args) becomes one AIMessage with those tool
    calls, and an exception is raised. `inputs` records the messages of every call and `bound` the
    tool names of every bind_tools call.
    """

    responses: list[Any]
    inputs: list[list[BaseMessage]] = []
    calls: int = 0
    bound: list[list[str]] = []  # tool names of every bind_tools call, in order

    def __init__(self, responses: list[Response], **kw: Any):
        super().__init__(responses=list(responses), inputs=[], bound=[], **kw)

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools: Any, **kw: Any) -> "ScriptedChatModel":
        self.bound.append([t["function"]["name"] if isinstance(t, dict) else t.name for t in tools])
        return self

    def _generate(self, messages: list[BaseMessage], stop: Any = None, run_manager: Any = None, **kw: Any) -> ChatResult:
        self.inputs.append(list(messages))
        if self.calls >= len(self.responses):
            raise AssertionError("scripted model ran out of responses")
        r = self.responses[self.calls]
        self.calls += 1
        if isinstance(r, Exception):
            raise r
        if isinstance(r, str):
            msg = AIMessage(content=r, usage_metadata=USAGE)
        else:
            calls = [{"id": f"call_{self.calls}_{i}", "name": n, "args": a} for i, (n, a) in enumerate(r)]
            msg = AIMessage(content="", tool_calls=calls, usage_metadata=USAGE)
        return ChatResult(generations=[ChatGeneration(message=msg)])
