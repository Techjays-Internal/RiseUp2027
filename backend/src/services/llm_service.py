"""Thin wrapper around the OpenAI SDK, pointed at the subAPI gateway.

subAPI exposes an OpenAI-compatible /v1/chat/completions endpoint backed by the
Claude CLI. This service converts SDK objects into plain Python data so the
agent loop does not depend on SDK types (and is easy to test with a fake).
"""

import time
from dataclasses import dataclass, field

import openai

from config import Settings


class LLMServiceError(RuntimeError):
    """Raised when the model call fails (connection, timeout, HTTP error, bad response)."""


@dataclass
class ToolCallRequest:
    id: str
    name: str
    arguments: str  # raw JSON string exactly as produced by the model


@dataclass
class LLMResponse:
    content: str | None
    tool_calls: list[ToolCallRequest] = field(default_factory=list)
    finish_reason: str | None = None
    usage: dict | None = None  # None means the gateway did not report usage
    latency_ms: float = 0.0


class LLMService:
    def __init__(self, settings: Settings, client: openai.OpenAI | None = None):
        self.model = settings.openai_model
        self.client = client or openai.OpenAI(
            base_url=settings.openai_base_url,
            api_key=settings.openai_api_key,
            timeout=settings.llm_timeout_seconds,
            # subAPI recommends no automatic retries (they waste subscription allowance).
            max_retries=settings.llm_max_retries,
        )

    def chat(self, messages: list[dict], tools: list[dict] | None = None) -> LLMResponse:
        kwargs = {"model": self.model, "messages": messages}
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"

        start = time.perf_counter()
        try:
            completion = self.client.chat.completions.create(**kwargs)
        except openai.APITimeoutError as exc:
            raise LLMServiceError(f"Model request timed out: {exc}") from exc
        except openai.APIConnectionError as exc:
            raise LLMServiceError(
                f"Could not connect to the LLM gateway. Is subAPI running? ({exc})"
            ) from exc
        except openai.APIStatusError as exc:
            raise LLMServiceError(f"LLM gateway returned HTTP {exc.status_code}: {exc.message}") from exc
        except openai.APIError as exc:
            raise LLMServiceError(f"LLM request failed: {exc}") from exc
        latency_ms = round((time.perf_counter() - start) * 1000, 1)

        if not getattr(completion, "choices", None):
            raise LLMServiceError("LLM response contained no choices.")

        choice = completion.choices[0]
        message = choice.message
        tool_calls = [
            ToolCallRequest(
                id=tc.id,
                name=tc.function.name,
                arguments=tc.function.arguments or "",
            )
            for tc in (message.tool_calls or [])
            if getattr(tc, "function", None) is not None
        ]

        usage = None
        if getattr(completion, "usage", None) is not None:
            usage = {
                "prompt_tokens": completion.usage.prompt_tokens,
                "completion_tokens": completion.usage.completion_tokens,
                "total_tokens": completion.usage.total_tokens,
            }

        return LLMResponse(
            content=message.content,
            tool_calls=tool_calls,
            finish_reason=choice.finish_reason,
            usage=usage,
            latency_ms=latency_ms,
        )
