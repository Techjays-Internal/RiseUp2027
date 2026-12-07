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
    """Raised when the model call fails (connection, timeout, HTTP error, bad response).

    str(error) is a safe, user-facing message. `error_type` classifies the failure
    (model_timeout, model_unavailable, model_rate_limited, model_server_error,
    model_http_error, model_bad_response, model_error); `detail` keeps the SDK's own
    text for the trace only; `latency_ms` is how long the failed call took.
    """

    def __init__(self, message: str, error_type: str = "model_error", detail: str | None = None,
                 latency_ms: float | None = None, status_code: int | None = None):
        super().__init__(message)
        self.error_type = error_type
        self.detail = detail
        self.latency_ms = latency_ms
        self.status_code = status_code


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
    response_model: str | None = None  # model id the gateway reported (Week 2 Day 4), if any


class LLMService:
    def __init__(self, settings: Settings, client: openai.OpenAI | None = None):
        self.model = settings.openai_model
        self.timeout_seconds = settings.llm_timeout_seconds
        self.connect_timeout_seconds = settings.llm_connect_timeout_seconds
        self.client = client or openai.OpenAI(
            base_url=settings.openai_base_url,
            api_key=settings.openai_api_key,
            # connect fails fast when subAPI is not running; read/write/pool use LLM_TIMEOUT_SECONDS.
            timeout=openai.Timeout(settings.llm_timeout_seconds, connect=settings.llm_connect_timeout_seconds),
            # The SDK owns LLM retries (with backoff and Retry-After). subAPI recommends none,
            # because retries waste subscription allowance, so the default is 0.
            max_retries=settings.llm_max_retries,
        )

    def chat(self, messages: list[dict], tools: list[dict] | None = None,
             timeout: float | None = None) -> LLMResponse:
        """One chat completion. `timeout` (seconds) can shorten this request below LLM_TIMEOUT_SECONDS,
        e.g. to the time left before the agent run's deadline (Week 2 Day 3)."""
        kwargs = {"model": self.model, "messages": messages}
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"
        effective_timeout = self.timeout_seconds
        if timeout is not None and timeout < self.timeout_seconds:
            effective_timeout = max(timeout, 0.001)
            kwargs["timeout"] = openai.Timeout(effective_timeout,
                                               connect=min(self.connect_timeout_seconds, effective_timeout))

        start = time.perf_counter()

        def fail(message: str, error_type: str, exc: Exception | None = None, status: int | None = None):
            return LLMServiceError(
                message, error_type=error_type, status_code=status,
                detail=f"{type(exc).__name__}: {exc}"[:300] if exc is not None else None,
                latency_ms=round((time.perf_counter() - start) * 1000, 1),
            )

        try:
            completion = self.client.chat.completions.create(**kwargs)
        except openai.APITimeoutError as exc:  # subclass of APIConnectionError: keep it first
            raise fail(f"The model request timed out after {effective_timeout:g}s.", "model_timeout", exc) from exc
        except openai.APIConnectionError as exc:
            raise fail("Could not connect to the LLM gateway. Is subAPI running?", "model_unavailable", exc) from exc
        except openai.APIStatusError as exc:
            code = exc.status_code
            if code == 429:
                raise fail("The LLM gateway is rate limiting requests (HTTP 429).", "model_rate_limited",
                           exc, code) from exc
            if code >= 500:
                raise fail(f"The LLM gateway returned a server error (HTTP {code}).", "model_server_error",
                           exc, code) from exc
            raise fail(f"The LLM gateway rejected the request (HTTP {code}).", "model_http_error", exc, code) from exc
        except openai.APIError as exc:
            raise fail("The model request failed.", "model_error", exc) from exc
        latency_ms = round((time.perf_counter() - start) * 1000, 1)

        try:
            return self._parse(completion, latency_ms)
        except (AttributeError, IndexError, KeyError, TypeError) as exc:
            raise fail("The LLM gateway returned a malformed response.", "model_bad_response", exc) from exc

    @staticmethod
    def _parse(completion, latency_ms: float) -> LLMResponse:
        if not getattr(completion, "choices", None):
            raise LLMServiceError("LLM response contained no choices.", error_type="model_bad_response",
                                  latency_ms=latency_ms)

        choice = completion.choices[0]
        message = choice.message
        if message is None:
            raise LLMServiceError("The LLM gateway returned a malformed response.", error_type="model_bad_response",
                                  detail="choice.message is missing", latency_ms=latency_ms)
        content = message.content if isinstance(message.content, str) or message.content is None else str(message.content)

        tool_calls, seen_ids = [], set()
        for index, tc in enumerate(message.tool_calls or []):
            function = getattr(tc, "function", None)
            name = getattr(function, "name", None)
            if function is None or not isinstance(name, str) or not name:
                continue  # unusable tool call; the registry would reject it anyway
            # subAPI emulates tool calling: make sure every call has a unique id, or the
            # tool results could not be matched to their calls on the next turn.
            call_id = tc.id if isinstance(tc.id, str) and tc.id else f"call_{index + 1}"
            if call_id in seen_ids:
                call_id = f"{call_id}_{index + 1}"
            seen_ids.add(call_id)
            arguments = function.arguments if isinstance(function.arguments, str) else ""
            tool_calls.append(ToolCallRequest(id=call_id, name=name, arguments=arguments))

        # Keep only the counts the gateway actually reported (ints); a missing field is left out, not zeroed.
        usage = None
        raw_usage = getattr(completion, "usage", None)
        if raw_usage is not None:
            usage = {key: value for key in ("prompt_tokens", "completion_tokens", "total_tokens")
                     if isinstance(value := getattr(raw_usage, key, None), int) and not isinstance(value, bool)}
            usage = usage or None
        response_model = getattr(completion, "model", None)

        return LLMResponse(
            content=content,
            tool_calls=tool_calls,
            finish_reason=choice.finish_reason,
            usage=usage,
            latency_ms=latency_ms,
            response_model=response_model if isinstance(response_model, str) and response_model else None,
        )
