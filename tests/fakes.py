"""Test doubles shared across suites."""
import copy
import json
from types import SimpleNamespace
from typing import Any, Literal

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage, convert_to_openai_messages
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import Field

from standup_copilot.domain.repositories.tracer import Tracer


class RecordingTracer(Tracer):
    def __init__(self, pricing=None) -> None:
        self.entries: list[dict] = []
        self._pricing = pricing

    def log(
        self,
        kind: Literal["model", "tool", "submit", "error"],
        name: str,
        input: Any,
        output: Any,
        tokens_in: int | None = None,
        tokens_out: int | None = None,
        latency_ms: int | None = None,
        error: str | None = None,
    ) -> None:
        self.entries.append(dict(
            kind=kind, name=name, input=input, output=output,
            tokens_in=tokens_in, tokens_out=tokens_out,
            latency_ms=latency_ms, error=error,
        ))

    def summary(self) -> dict:
        def total(key: str) -> int:
            return sum(e[key] or 0 for e in self.entries)

        return {
            "steps": len(self.entries),
            "model_calls": sum(e["kind"] == "model" for e in self.entries),
            "tool_calls": sum(e["kind"] == "tool" for e in self.entries),
            "tokens_in": total("tokens_in"),
            "tokens_out": total("tokens_out"),
            "latency_ms": total("latency_ms"),
            "cost_usd": sum(self._pricing.cost(e["tokens_in"], e["tokens_out"])
                            for e in self.entries if e["kind"] == "model")
            if self._pricing else 0.0,
        }

    @property
    def location(self) -> str:
        return "memory"


def fake_tool_call(call_id: str, name: str, args: dict | str) -> SimpleNamespace:
    """Mimics an OpenAI SDK tool call; ``args`` may be a raw JSON string."""
    arguments = args if isinstance(args, str) else json.dumps(args)
    return SimpleNamespace(
        id=call_id, type="function",
        function=SimpleNamespace(name=name, arguments=arguments),
    )


def fake_response(
    content: str | None = None,
    tool_calls: list | None = None,
    tokens_in: int = 10,
    tokens_out: int = 5,
) -> SimpleNamespace:
    """Mimics an OpenAI SDK chat completion response."""
    message = SimpleNamespace(role="assistant", content=content, tool_calls=tool_calls)
    return SimpleNamespace(
        choices=[SimpleNamespace(message=message, finish_reason="stop")],
        usage=SimpleNamespace(prompt_tokens=tokens_in, completion_tokens=tokens_out),
    )


class ScriptedLLM:
    """Fake OpenAI client: ``.chat.completions.create(**kw)`` pops the next
    scripted response (or raises it if it is an exception) and records ``kw``."""

    def __init__(self, script: list) -> None:
        self._script = list(script)
        self.requests: list[dict] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kw: Any) -> Any:
        self.requests.append(copy.deepcopy(kw))
        if not self._script:
            raise AssertionError("ScriptedLLM: script exhausted")
        nxt = self._script.pop(0)
        if isinstance(nxt, BaseException):
            raise nxt
        return nxt


class ScriptedChatModel(BaseChatModel):
    """Fake LangChain chat model: each ``invoke`` pops the next scripted reply
    (an ``AIMessage``, any other message, or an exception to raise) and records
    the request's messages as OpenAI-style dicts in ``requests``."""

    script: list[Any] = Field(default_factory=list)
    requests: list[list[dict]] = Field(default_factory=list)
    bound_tools: list[Any] | None = None

    def __init__(self, script: list, **kw: Any) -> None:
        super().__init__(script=list(script), **kw)

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools: Any, **kw: Any) -> "ScriptedChatModel":
        self.bound_tools = list(tools)
        return self

    def _generate(self, messages: list[BaseMessage], stop: Any = None,
                  run_manager: Any = None, **kw: Any) -> ChatResult:
        self.requests.append(convert_to_openai_messages(messages))
        if not self.script:
            raise AssertionError("ScriptedChatModel: script exhausted")
        nxt = self.script.pop(0)
        if isinstance(nxt, BaseException):
            raise nxt
        return ChatResult(generations=[ChatGeneration(message=nxt)])
