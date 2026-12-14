"""LLM access: SubAPI (OpenAI-compatible Chat Completions) or a deterministic mock.

SubAPI rules we follow (see DECISIONS.md):
- Chat Completions only; no temperature/top_p/max_tokens/stop/seed or any other unknown field.
- No native tool calling: we ask for a JSON object (response_format json_object) and validate it with Pydantic.
- timeout=VERDICTIQ_LLM_TIMEOUT_S (150), max_retries=0 in the SDK; we retry (VERDICTIQ_LLM_MAX_RETRIES total
  attempts, default 3, backoff 1/2/4 s capped at 8 s) only on read timeout, HTTP 5xx, a connection dropped
  mid-request and 429 (honouring Retry-After). Each retry is traced as a `retry` event.
- Per-run caps: `run_case` passes a RunBudget (harness/budget.py) to `reset_budget(budget)`; every call is
  checked against it (calls, cost, wall time) before any request is sent, and a hit raises BudgetExceeded
  (an LLMBudgetExceeded). Without a budget, the old VERDICTIQ_MAX_LLM_CALLS counter applies.
"""
from __future__ import annotations

import json
import math
import random
import re
import time
from typing import TYPE_CHECKING, Any, Callable, Literal, TypeVar

import httpx
import openai
from pydantic import BaseModel, ValidationError

from .config import Settings
from .harness.faults import Faults
from .trace import Tracer

if TYPE_CHECKING:
    from .harness.budget import RunBudget

T = TypeVar("T", bound=BaseModel)


class LLMUnavailable(RuntimeError):
    """The endpoint cannot be reached (SubAPI not running)."""


class LLMError(RuntimeError):
    """The call failed or returned output we could not validate."""


class LLMTransient(LLMError):
    """A retryable failure (timeout, 5xx, dropped connection, 429). Raised by _chat; retried by _chat_with_retry."""

    def __init__(self, message: str, reason: Literal["timeout", "http_5xx", "connection_dropped", "rate_limited"],
                 retry_after: float | None = None):
        super().__init__(message)
        self.reason = reason
        self.retry_after = retry_after


class LLMBudgetExceeded(LLMError):
    """The per-run LLM call budget is used up; no request was sent."""


def unreachable_message(base_url: str) -> str:
    return (f"LLM endpoint not reachable at {base_url} — start SubAPI (`npm start` in the subAPI folder) "
            f"and retry.")


def extract_json(text: str) -> dict[str, Any]:
    """Parse a JSON object, tolerating ```json fences or chatter around it."""
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    if fence:
        text = fence.group(1)
    try:
        obj = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            raise
        obj = json.loads(text[start:end + 1])
    if not isinstance(obj, dict):
        raise json.JSONDecodeError("not a JSON object", text, 0)
    return obj


def backoff_s(attempt: int) -> float:
    """Seconds to wait after failed attempt `attempt` (1-based): 1, 2, 4, capped at 8, with +/-20% jitter."""
    return min(1.0 * 2 ** (attempt - 1), 8.0) * random.uniform(0.8, 1.2)


class BaseLLM:
    name = "base"
    is_mock = False

    def __init__(self, settings: Settings):
        self.settings = settings
        self.max_calls: int = settings.max_llm_calls
        self.calls_made: int = 0
        # Events raised inside _chat (e.g. 429 retries); complete_json flushes them to the tracer.
        self._pending_events: list[dict[str, Any]] = []
        self.faults: Faults = Faults()  # injected LLM faults (VERDICTIQ_FAULTS / --fault); empty by default
        self.budget: RunBudget | None = None
        self.model_override: str | None = None  # set per run by run_case(weaken="small_model") only

    def reset_budget(self, budget: RunBudget | None = None) -> None:
        """Start a new run: zero the per-run call counter and use `budget` (if given) for every cap."""
        self.calls_made = 0
        self.budget = budget

    def _check_budget(self, tracer: Tracer, node: str, purpose: str) -> None:
        if self.budget is None:
            try:
                self._spend_call()
            except LLMBudgetExceeded as exc:
                tracer.emit("error", node, "budget_exceeded", error=str(exc), purpose=purpose,
                            calls_made=self.calls_made, max_calls=self.max_calls)
                raise
            return
        try:
            self.budget.check_llm()
        except LLMBudgetExceeded as exc:
            if getattr(exc, "first", False):
                tracer.emit("budget_stop", node, exc.cap, error=str(exc), cap=exc.cap, value=exc.value,
                            limit=exc.limit, purpose=purpose)
            raise

    def _check_wait(self, wait: float, context: dict[str, Any]) -> None:
        """Wall-time check between retry attempts; queues the one budget_stop event (flushed by complete_json)."""
        if self.budget is None:
            return
        try:
            self.budget.check_wait(wait)
        except LLMBudgetExceeded as stop:
            if getattr(stop, "first", False):
                self._pending_events.append({"kind": "budget_stop", "name": stop.cap, "error": str(stop),
                                             "cap": stop.cap, "value": stop.value, "limit": stop.limit,
                                             "purpose": context.get("purpose", "")})
            raise

    def _spend_call(self) -> None:
        if self.calls_made >= self.max_calls:
            raise LLMBudgetExceeded(f"LLM call budget exceeded ({self.max_calls} calls per run)")
        self.calls_made += 1

    def _flush_events(self, tracer: Tracer, node: str) -> None:
        events, self._pending_events = self._pending_events, []
        for ev in events:
            tracer.emit(ev.pop("kind"), node, ev.pop("name"), **ev)

    def _chat(self, messages: list[dict[str, str]], *, model: str, json_mode: bool,
              context: dict[str, Any]) -> tuple[str, int, int]:
        raise NotImplementedError

    def _chat_with_retry(self, messages: list[dict[str, str]], *, model: str, json_mode: bool,
                         context: dict[str, Any]) -> tuple[str, int, int]:
        """Call _chat, retrying LLMTransient up to settings.max_retries total attempts with backoff."""
        max_attempts = max(1, self.settings.max_retries)
        for attempt in range(1, max_attempts + 1):
            try:
                fault = self.faults.next_llm_fault()
                if fault == "timeout":
                    raise LLMTransient("injected fault: timeout", "timeout")
                if fault == "http500":
                    raise LLMTransient("injected fault: HTTP 500", "http_5xx")
                return self._chat(messages, model=model, json_mode=json_mode, context=context)
            except LLMTransient as exc:
                if attempt >= max_attempts:
                    raise LLMError(f"{exc.reason}: retries exhausted ({attempt} attempts)") from None
                if (exc.reason == "rate_limited" and exc.retry_after is not None
                        and math.isfinite(exc.retry_after)):
                    wait = min(max(exc.retry_after, 0.0), 60.0)  # a negative Retry-After must not reach sleep()
                else:
                    wait = backoff_s(attempt)
                self._check_wait(wait, context)  # a retry must not outlive the wall-time cap
                self._pending_events.append({"kind": "retry", "name": exc.reason, "attempt": attempt,
                                             "backoff_ms": wait * 1000, "error": str(exc)[:200]})
                time.sleep(wait)
                if self.budget is not None:
                    self._check_wait(0.0, context)  # slept past the cap (e.g. a long Retry-After): no retry
        raise LLMError("retries exhausted")  # pragma: no cover

    def cost(self, tokens_in: int, tokens_out: int) -> float:
        s = self.settings
        return tokens_in / 1e6 * s.cost_in_per_mtok + tokens_out / 1e6 * s.cost_out_per_mtok

    def complete_json(self, *, system: str, user: str, schema: type[T], purpose: str, node: str,
                      tracer: Tracer, context: dict[str, Any] | None = None, model: str | None = None) -> T:
        """One JSON call, validated with `schema`. One repair attempt if the JSON is invalid."""
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        model = model or self.model_override or self.settings.model
        last_err = ""
        for attempt in (1, 2):
            self._check_budget(tracer, node, purpose)
            t0 = time.perf_counter()
            try:
                text, tin, tout = self._chat_with_retry(messages, model=model, json_mode=True, context=context or {})
            except LLMUnavailable:
                self._flush_events(tracer, node)
                tracer.emit("error", node, purpose, error="endpoint unreachable")
                raise
            except LLMError as exc:
                if self.budget is not None:
                    self.budget.record_llm(0.0)  # the call was made (and failed): it still counts
                self._flush_events(tracer, node)
                tracer.emit("llm_call", node, purpose, input=user, prompt_chars=len(user), error=str(exc),
                            latency_ms=(time.perf_counter() - t0) * 1000, model=model, llm=self.name)
                raise
            self._flush_events(tracer, node)
            ms = (time.perf_counter() - t0) * 1000
            if self.budget is not None:
                self.budget.record_llm(self.cost(tin, tout))  # every response, valid JSON or not
            try:
                parsed = schema.model_validate(extract_json(text))
                tracer.emit("llm_call", node, purpose, input=user, prompt_chars=len(user), output=text, tokens_in=tin, tokens_out=tout,
                            latency_ms=ms, cost_usd=self.cost(tin, tout), model=model, llm=self.name, attempt=attempt)
                return parsed
            except (json.JSONDecodeError, ValidationError) as exc:
                last_err = f"invalid JSON for {schema.__name__}: {str(exc)[:200]}"
                tracer.emit("llm_call", node, purpose, input=user, prompt_chars=len(user), output=text, tokens_in=tin, tokens_out=tout,
                            latency_ms=ms, cost_usd=self.cost(tin, tout), error=last_err, model=model,
                            llm=self.name, attempt=attempt)
                messages = messages + [
                    {"role": "assistant", "content": text},
                    {"role": "user", "content": "That was not valid. Reply with ONLY one JSON object matching the "
                                                "requested keys. No prose, no code fences."},
                ]
        raise LLMError(last_err)


class SubAPILLM(BaseLLM):
    name = "subapi"

    def __init__(self, settings: Settings):
        super().__init__(settings)
        self.client = openai.OpenAI(base_url=settings.base_url, api_key=settings.api_key,
                                    timeout=settings.timeout_s, max_retries=0)

    def _chat(self, messages, *, model, json_mode, context):
        kwargs: dict[str, Any] = {"model": model, "messages": messages}
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        try:
            resp = self.client.chat.completions.create(**kwargs)
        # Order matters: APITimeoutError subclasses APIConnectionError.
        except (openai.APITimeoutError, httpx.TimeoutException) as exc:
            # The SDK may use its own httpx build, so match the cause by class name.
            if "ConnectTimeout" in (type(exc).__name__, type(exc.__cause__).__name__):
                raise LLMUnavailable(unreachable_message(self.settings.base_url)) from None  # never connected
            raise LLMTransient(f"timed out after {self.settings.timeout_s:.0f}s", "timeout") from None
        except openai.RateLimitError as exc:
            raise LLMTransient(f"HTTP 429: {str(exc.message)[:160]}", "rate_limited",
                               _header_retry_after(exc.response)) from None
        except (openai.APIConnectionError, httpx.TransportError) as exc:
            if _is_connect_failure(exc):
                raise LLMUnavailable(unreachable_message(self.settings.base_url)) from None
            raise LLMTransient(f"connection dropped: {type(exc.__cause__ or exc).__name__}",
                               "connection_dropped") from None
        except openai.APIStatusError as exc:
            if exc.status_code >= 500:
                raise LLMTransient(f"HTTP {exc.status_code}: {str(exc.message)[:160]}", "http_5xx") from None
            raise LLMError(f"HTTP {exc.status_code}: {str(exc.message)[:200]}") from None
        except (openai.APIError, ValueError, TypeError) as exc:  # e.g. HTML body / undecodable JSON
            raise LLMError(f"malformed reply from gateway: {type(exc).__name__}: {str(exc)[:160]}") from None
        return _parse_completion(resp)

    def ping(self) -> None:
        """Cheap reachability check (GET /health, no model call)."""
        url = self.settings.base_url.rstrip("/").removesuffix("/v1") + "/health"
        try:
            httpx.get(url, timeout=5, headers={"Authorization": f"Bearer {self.settings.api_key}"})
        except httpx.HTTPError:
            raise LLMUnavailable(unreachable_message(self.settings.base_url)) from None


def _parse_completion(resp: Any) -> tuple[str, int, int]:
    """Pull (text, tokens_in, tokens_out) out of a ChatCompletion, or raise LLMError if it is malformed."""
    try:
        choices = getattr(resp, "choices", None)
        if not choices:
            raise LLMError(f"malformed reply from gateway: no choices ({str(resp)[:120]!r})")
        content = choices[0].message.content
        if content is None:
            raise LLMError("malformed reply from gateway: empty message content")
        if not isinstance(content, str):
            raise LLMError(f"malformed reply from gateway: content is {type(content).__name__}")
        usage = getattr(resp, "usage", None)
        tin = int(getattr(usage, "prompt_tokens", 0) or 0) if usage else 0
        tout = int(getattr(usage, "completion_tokens", 0) or 0) if usage else 0
        return content, tin, tout
    except LLMError:
        raise
    except (AttributeError, IndexError, KeyError, TypeError, ValueError) as exc:
        raise LLMError(f"malformed reply from gateway: {type(exc).__name__}: {str(exc)[:160]}") from None


def _header_retry_after(response: httpx.Response | None) -> float | None:
    try:
        return float(response.headers.get("retry-after", "")) if response is not None else None
    except ValueError:
        return None


def _is_connect_failure(exc: BaseException) -> bool:
    """True when we never reached the server (connection refused / DNS / connect timeout)."""
    seen = 0
    while exc is not None and seen < 5:
        if type(exc).__name__ in ("ConnectError", "ConnectTimeout"):
            return True
        exc = exc.__cause__ or exc.__context__
        seen += 1
    return False


# --- Mock --------------------------------------------------------------------------
MockPolicy = Callable[[str, dict[str, Any]], dict[str, Any]]


def default_mock_policy(purpose: str, context: dict[str, Any]) -> dict[str, Any]:
    """Deterministic stand-in for the model. Proves the pipeline, not the model's judgement."""
    if purpose == "investigate":
        steps = context.get("steps", [])
        tried = [s["action"] for s in steps]
        if steps and steps[-1].get("outcome") in ("explained", "conflict"):
            return {"tool": "conclude", "args": {"reason": "evidence found"}, "reason": "evidence found"}
        line_id, invoice_number = context.get("line_id"), context.get("invoice_number")
        if "find_amendment" not in tried:
            return {"tool": "find_amendment", "args": {"line_id": line_id}, "reason": "check amendment"}
        if "find_credit_note" not in tried:
            return {"tool": "find_credit_note", "args": {"invoice_number": invoice_number, "line_id": line_id},
                    "reason": "check credit note"}
        return {"tool": "conclude", "args": {"reason": "nothing explains the difference"},
                "reason": "nothing explains the difference"}
    if purpose == "report":
        return {"explanation": context.get("template_explanation", "")}
    if purpose == "raw_loop":
        tried = [s["tool"] for s in context.get("steps", [])]
        if "get_invoice_line" not in tried:
            return {"action": "get_invoice_line", "args": {"line_id": context.get("line_id")}, "reason": "read billed rate"}
        if "get_contract_rate" not in tried:
            return {"action": "get_contract_rate", "args": context.get("lane_args", {}), "reason": "read contract rate"}
        return {"action": "conclude", "args": {"verdict": context.get("mock_verdict", "MISMATCH")}, "reason": "compared"}
    return {}


class MockLLM(BaseLLM):
    name = "mock"
    is_mock = True  # lets the graph label mock outputs "(mock)"

    def __init__(self, settings: Settings, policy: MockPolicy = default_mock_policy,
                 tokens: tuple[int, int] = (0, 0)):
        super().__init__(settings)
        self.policy = policy
        self.tokens = tokens  # (in, out) reported per call, so cost caps can be tested offline

    def _chat(self, messages, *, model, json_mode, context):
        purpose = context.get("purpose", "")
        return json.dumps(self.policy(purpose, context)), *self.tokens

    def complete_json(self, **kw):  # type: ignore[override]
        kw["context"] = {**(kw.get("context") or {}), "purpose": kw["purpose"]}
        kw["model"] = f"mock({self.model_override})" if self.model_override else "mock"  # weak model id is traced
        return super().complete_json(**kw)


def make_llm(settings: Settings) -> BaseLLM:
    if settings.llm_mode == "mock":
        return MockLLM(settings)
    if settings.llm_mode == "subapi":
        return SubAPILLM(settings)
    raise ValueError(f"unknown llm mode {settings.llm_mode!r} (use 'subapi' or 'mock')")
