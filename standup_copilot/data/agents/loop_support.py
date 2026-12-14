"""Model-call plumbing shared by the hand-rolled agent loops (extraction and
research): normalise SDK replies, call the model with tracing, decode args."""
import json
import time
from dataclasses import dataclass
from typing import Any

import openai

from standup_copilot.data.agents.retry import with_backoff
from standup_copilot.data.agents.model_errors import model_failure
from standup_copilot.domain.repositories.tracer import Tracer


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: Any


@dataclass(frozen=True)
class Reply:
    """A model reply normalised from the SDK response shape."""
    content: str | None
    tool_calls: list[ToolCall]


class ModelCallFailed(Exception):
    """Carries the finished outcome error text (outage or model error)."""


def normalise(response: Any) -> Reply:
    """Read every field the loop needs; raises on any malformed shape."""
    message = response.choices[0].message
    content = message.content
    if content is not None and not isinstance(content, str):
        raise TypeError(f"message content is {type(content).__name__}, not str")
    calls = [
        ToolCall(str(tc.id), str(tc.function.name), tc.function.arguments)
        for tc in (message.tool_calls or [])
    ]
    return Reply(content, calls)


def ms_since(start: float) -> int:
    return int((time.monotonic() - start) * 1000)


def decode_args(raw: Any) -> dict | None:
    if raw is None or raw == "":
        return {}
    try:
        args = json.loads(raw)
    except (TypeError, ValueError):
        return None
    return args if isinstance(args, dict) else None


def call_model(client: Any, model: str, messages: list[dict],
               tools: list[dict] | None, tracer: Tracer) -> Reply:
    """One traced chat completion; raises ``ModelCallFailed`` on any failure."""
    kwargs: dict[str, Any] = {"model": model, "messages": messages}
    if tools:
        kwargs["tools"] = tools
    trace_input = {"n_messages": len(messages), "last_message": messages[-1]}
    start = time.monotonic()
    try:
        response = with_backoff(lambda: client.chat.completions.create(**kwargs),
                                tracer, trace_input)
        message = normalise(response)
    except openai.APIError as e:
        detail = f"{type(e).__name__}: {e}"
        tracer.log("error", "model", trace_input, None, latency_ms=ms_since(start), error=detail)
        raise ModelCallFailed(model_failure(e, detail)) from e
    except (AttributeError, IndexError, KeyError, TypeError, ValueError) as e:
        detail = f"malformed response: {type(e).__name__}: {e}"
        tracer.log("error", "model", trace_input, None, latency_ms=ms_since(start), error=detail)
        raise ModelCallFailed(model_failure(e, detail)) from e
    except Exception as e:  # e.g. a raw transport error: never raise out of run()
        detail = f"{type(e).__name__}: {e}"
        tracer.log("error", "model", trace_input, None, latency_ms=ms_since(start), error=detail)
        raise ModelCallFailed(model_failure(e, detail)) from e

    usage = getattr(response, "usage", None)
    tracer.log(
        "model", model, trace_input,
        {"content": message.content,
         "tool_calls": [{"name": tc.name, "arguments": tc.arguments}
                        for tc in message.tool_calls]},
        tokens_in=getattr(usage, "prompt_tokens", None),
        tokens_out=getattr(usage, "completion_tokens", None),
        latency_ms=ms_since(start),
    )
    return message
