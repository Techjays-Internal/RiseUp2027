"""Model adapter for Telltale's own LLM calls (DECISIONS.md D-07).

``complete(model, prompt, schema)`` routes on the model string:

* ``claude-code/<model>`` runs Claude Code headless::

      claude -p --output-format json --model <model> --tools "" --no-session-persistence \
             [--json-schema <schema>] [--system-prompt <text>] [--max-budget-usd <usd>]

  with the prompt on stdin, from an empty temporary directory (no project files, no tools).
  Fields read from the JSON result: ``result`` (text), ``structured_output`` (parsed object
  when ``--json-schema`` is given), ``is_error``/``subtype``, ``total_cost_usd``,
  ``usage.{input_tokens, cache_creation_input_tokens, cache_read_input_tokens,
  output_tokens}``, ``duration_ms``.
* anything else goes to LiteLLM (imported lazily; a clear error if it isn't installed).

Every call has a timeout and raises an ``LLMError`` subclass on failure: callers decide the
fallback (the scanner falls back to rule-based names). Calls are traced through
OpenTelemetry when it is importable (the Telltale SDK installs the tracer provider), so
Telltale traces itself; without it tracing is a no-op.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from typing import Any

from telltale_core.patterns import redact

CLAUDE_CODE_PREFIX = "claude-code/"
CLAUDE_BIN = "claude"  # looked up on PATH
DEFAULT_TIMEOUT_S = 120.0
CLAUDE_INSTALL_HINT = (
    "install Claude Code (`npm install -g @anthropic-ai/claude-code`, see "
    "https://docs.claude.com/en/docs/claude-code) and run `claude` once to log in, "
    "or set models.scanner to a LiteLLM model string"
)
LITELLM_INSTALL_HINT = "install LiteLLM (`uv add litellm`) or use a claude-code/<model> string"


class LLMError(RuntimeError):
    """A model call failed. ``hint`` says how to fix it, when known."""

    def __init__(self, message: str, *, hint: str | None = None) -> None:
        super().__init__(message)
        self.hint = hint


class LLMUnavailable(LLMError):
    """The backend (Claude Code CLI or LiteLLM) is not installed."""


class LLMTimeout(LLMError):
    """The call took longer than its timeout and was stopped."""


class LLMCallFailed(LLMError):
    """The backend ran but returned an error or unreadable output."""


@dataclass(frozen=True)
class LLMResult:
    text: str
    parsed: Any | None
    model: str
    provider: str  # "claude-code" | "litellm"
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    latency_ms: float = 0.0
    extra: dict[str, Any] = field(default_factory=dict)


def is_claude_code(model: str) -> bool:
    return model.startswith(CLAUDE_CODE_PREFIX)


def complete(
    model: str,
    prompt: str,
    schema: dict[str, Any] | None = None,
    *,
    system: str | None = None,
    timeout_s: float = DEFAULT_TIMEOUT_S,
    max_budget_usd: float | None = None,
) -> LLMResult:
    """Run one completion. Raises ``LLMError`` (never hangs past ``timeout_s``)."""
    if not model or not model.strip():
        raise LLMError("no model configured", hint="set models.scanner in telltale.config.yaml")
    started = time.monotonic()
    with _span(model) as span:
        try:
            if is_claude_code(model):
                result = _claude_code(model, prompt, schema, system, timeout_s, max_budget_usd)
            else:
                result = _litellm(model, prompt, schema, system, timeout_s)
        except LLMError as exc:
            _span_error(span, exc)
            raise
        _span_result(span, result, started)
        return result


# --- Claude Code headless -----------------------------------------------------------------


def claude_code_command(
    model: str,
    schema: dict[str, Any] | None = None,
    system: str | None = None,
    max_budget_usd: float | None = None,
    binary: str = CLAUDE_BIN,
) -> list[str]:
    name = model[len(CLAUDE_CODE_PREFIX) :] if is_claude_code(model) else model
    cmd = [binary, "-p", "--output-format", "json", "--model", name]
    cmd += ["--tools", "", "--no-session-persistence"]
    if schema is not None:
        cmd += ["--json-schema", json.dumps(schema, separators=(",", ":"))]
    if system:
        cmd += ["--system-prompt", system]
    if max_budget_usd is not None:
        cmd += ["--max-budget-usd", f"{max(max_budget_usd, 0.0):.4f}"]
    return cmd


def _claude_code(
    model: str,
    prompt: str,
    schema: dict[str, Any] | None,
    system: str | None,
    timeout_s: float,
    max_budget_usd: float | None,
) -> LLMResult:
    binary = shutil.which(CLAUDE_BIN)
    if binary is None:
        raise LLMUnavailable(
            "Claude Code CLI (`claude`) not found on PATH", hint=CLAUDE_INSTALL_HINT
        )
    cmd = claude_code_command(model, schema, system, max_budget_usd, binary=binary)
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="telltale-llm-") as cwd:
        try:
            proc = subprocess.run(
                cmd,
                input=prompt,
                capture_output=True,
                text=True,
                timeout=timeout_s,
                cwd=cwd,
                check=False,
            )
        except subprocess.TimeoutExpired:
            raise LLMTimeout(f"claude -p timed out after {timeout_s:.0f}s") from None
        except OSError as exc:
            raise LLMUnavailable(f"could not run claude: {exc}", hint=CLAUDE_INSTALL_HINT) from None
    latency_ms = (time.monotonic() - started) * 1000
    if proc.returncode != 0:
        tail = redact((proc.stderr or proc.stdout or "").strip()[-300:]).text
        raise LLMCallFailed(
            f"claude -p exited with code {proc.returncode}: {tail or 'no output'}",
            hint=CLAUDE_INSTALL_HINT,
        )
    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError:
        raise LLMCallFailed("claude -p returned output that is not JSON") from None
    if not isinstance(data, dict):
        raise LLMCallFailed("claude -p returned an unexpected JSON shape")
    if data.get("is_error"):
        raise LLMCallFailed(f"claude -p reported an error: {data.get('subtype', 'error')}")
    text = data.get("result") or ""
    parsed = data.get("structured_output")
    if parsed is None and schema is not None:
        parsed = parse_json(text)
    usage = data.get("usage") or {}
    input_tokens = sum(
        int(usage.get(k) or 0)
        for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
    )
    return LLMResult(
        text=text if isinstance(text, str) else json.dumps(text),
        parsed=parsed,
        model=model,
        provider="claude-code",
        input_tokens=input_tokens,
        output_tokens=int(usage.get("output_tokens") or 0),
        cost_usd=float(data.get("total_cost_usd") or 0.0),
        latency_ms=float(data.get("duration_ms") or latency_ms),
        extra={"session_id": data.get("session_id"), "num_turns": data.get("num_turns")},
    )


# --- LiteLLM ------------------------------------------------------------------------------


def _litellm(
    model: str,
    prompt: str,
    schema: dict[str, Any] | None,
    system: str | None,
    timeout_s: float,
) -> LLMResult:
    try:
        import litellm  # noqa: PLC0415 - optional dependency, imported lazily
    except ImportError:
        raise LLMUnavailable("LiteLLM is not installed", hint=LITELLM_INSTALL_HINT) from None
    messages = [{"role": "system", "content": system}] if system else []
    messages.append({"role": "user", "content": prompt})
    kwargs: dict[str, Any] = {"model": model, "messages": messages, "timeout": timeout_s}
    if schema is not None:
        kwargs["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": "result", "schema": schema},
        }
    started = time.monotonic()
    try:
        resp = litellm.completion(**kwargs)
    except Exception as exc:  # LiteLLM raises many provider-specific types
        name = exc.__class__.__name__
        if "timeout" in name.lower():
            raise LLMTimeout(f"LiteLLM call timed out after {timeout_s:.0f}s") from None
        raise LLMCallFailed(f"LiteLLM call failed: {name}: {redact(str(exc)).text[:300]}") from None
    text = resp.choices[0].message.content or ""
    usage = getattr(resp, "usage", None)
    try:
        cost = float(litellm.completion_cost(completion_response=resp) or 0.0)
    except Exception:
        cost = 0.0
    return LLMResult(
        text=text,
        parsed=parse_json(text) if schema is not None else None,
        model=model,
        provider="litellm",
        input_tokens=int(getattr(usage, "prompt_tokens", 0) or 0),
        output_tokens=int(getattr(usage, "completion_tokens", 0) or 0),
        cost_usd=cost,
        latency_ms=(time.monotonic() - started) * 1000,
    )


_FENCE_RE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL)


def parse_json(text: str) -> Any | None:
    """Parse a JSON reply, tolerating a surrounding code fence. None if it isn't JSON."""
    if not isinstance(text, str):
        return None
    s = text.strip()
    m = _FENCE_RE.match(s)
    if m:
        s = m.group(1)
    try:
        return json.loads(s)
    except (json.JSONDecodeError, ValueError):
        return None


# --- self-tracing (no-op unless OpenTelemetry is importable) -------------------------------


class _NullSpan:
    def __enter__(self) -> _NullSpan:
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def set_attribute(self, key: str, value: Any) -> None:
        return None


def _span(model: str) -> Any:
    if os.environ.get("TELLTALE_ENABLED", "true").lower() == "false":
        return _NullSpan()
    try:
        from opentelemetry import trace  # noqa: PLC0415 - optional

        tracer = trace.get_tracer("telltale.self")
        span_cm = tracer.start_as_current_span(f"chat {model}")
    except Exception:
        return _NullSpan()
    return span_cm


def _span_result(span: Any, result: LLMResult, started: float) -> None:
    try:
        span.set_attribute("telltale.event.type", "llm_call")
        span.set_attribute("gen_ai.operation.name", "chat")
        span.set_attribute("gen_ai.provider.name", result.provider)
        span.set_attribute("gen_ai.request.model", result.model)
        span.set_attribute("gen_ai.usage.input_tokens", result.input_tokens)
        span.set_attribute("gen_ai.usage.output_tokens", result.output_tokens)
        span.set_attribute("telltale.cost_usd", result.cost_usd)
        span.set_attribute("telltale.latency_ms", (time.monotonic() - started) * 1000)
    except Exception:
        pass


def _span_error(span: Any, exc: LLMError) -> None:
    try:
        span.set_attribute("telltale.event.type", "llm_call")
        span.set_attribute("error.type", exc.__class__.__name__)
    except Exception:
        pass
