"""Scripted responses for ``proxy.mode: script`` (D-08).

The Nth request of a run is answered with the Nth response of the scenario's script, in the
caller's provider format (OpenAI or Anthropic, streaming or not). File format
(``fixtures/scenarios/<target>/script.yaml``; full reference in ``bridges/proxy/README.md``)::

    version: 1
    scenario: react-agent-secret-leak      # optional; defaults to the parent folder name
    responses:
      - text: "Let me read the config."    # assistant text (optional if tool_calls given)
        tool_calls:                         # optional
          - name: read_file
            input: {path: ".env"}
            id: toolu_01                    # optional; generated deterministically if absent
        stop_reason: tool_use               # optional; inferred from tool_calls
        usage: {input_tokens: 420, output_tokens: 88}   # optional; estimated if absent
      - raw:                                # verbatim provider body (format must match)
          format: anthropic
          body: {...}
      - error: {status: 429, message: "rate limited"}  # a provider-shaped error reply
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from telltale_proxy import formats


class ScriptError(Exception):
    """The script file is missing or invalid."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ScriptToolCall(_Strict):
    name: str
    input: dict[str, Any] = Field(default_factory=dict)
    id: str | None = None


class ScriptUsage(_Strict):
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    cache_read: int = Field(default=0, ge=0)
    cache_write: int = Field(default=0, ge=0)


class ScriptRaw(_Strict):
    format: Literal["openai", "anthropic"]
    body: dict[str, Any]


class ScriptErrorReply(_Strict):
    status: int = Field(ge=400, le=599)
    message: str
    type: str | None = None


class ScriptStep(_Strict):
    text: str | None = None
    tool_calls: list[ScriptToolCall] = Field(default_factory=list)
    stop_reason: str | None = None
    usage: ScriptUsage | None = None
    raw: ScriptRaw | None = None
    error: ScriptErrorReply | None = None

    @model_validator(mode="after")
    def _one_kind(self) -> ScriptStep:
        shorthand = self.text is not None or bool(self.tool_calls)
        kinds = sum([shorthand, self.raw is not None, self.error is not None])
        if kinds != 1:
            raise ValueError("each response needs exactly one of: text/tool_calls, raw, error")
        return self


class ScriptFile(_Strict):
    version: Literal[1] = 1
    scenario: str | None = None
    responses: list[ScriptStep] = Field(min_length=1)


def load_script(path: str | Path) -> ScriptFile:
    """Parse and validate a scripted-responses file; errors name the file and field."""
    p = Path(path)
    if not p.is_file():
        raise ScriptError(f"{p}: script file not found")
    try:
        data = yaml.safe_load(p.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ScriptError(f"{p}: invalid YAML ({exc})") from None
    try:
        script = ScriptFile.model_validate(data)
    except ValidationError as exc:
        first = exc.errors()[0]
        loc = ".".join(str(x) for x in first["loc"])
        raise ScriptError(f"{p}: {loc}: {first['msg']}") from None
    if script.scenario is None:
        script.scenario = p.parent.name or p.stem
    return script


def _estimate_tokens(obj: Any) -> int:
    return max(1, len(json.dumps(obj, sort_keys=True, ensure_ascii=False)) // 4)


def render_step(
    step: ScriptStep, *, fmt: str, request: dict[str, Any], index: int, scenario: str
) -> tuple[int, dict[str, Any]]:
    """(status, full response body) for a scripted step answering ``request`` in ``fmt``."""
    if step.error is not None:
        return step.error.status, formats.error_body(
            fmt, step.error.status, step.error.message, step.error.type
        )
    if step.raw is not None:
        if step.raw.format != fmt:
            msg = (
                f"script {scenario!r} response {index + 1} is raw {step.raw.format} but "
                f"request {index + 1} speaks {fmt}"
            )
            return 400, formats.error_body(fmt, 400, msg)
        return 200, step.raw.body
    usage = step.usage or ScriptUsage()
    produced = {"text": step.text, "tool_calls": [c.model_dump() for c in step.tool_calls]}
    reply = formats.ScriptedReply(
        text=step.text,
        tool_calls=[formats.ToolCall(c.name, c.input, c.id) for c in step.tool_calls],
        stop_reason=step.stop_reason,
        usage_in=usage.input_tokens
        if usage.input_tokens is not None
        else _estimate_tokens([request.get("system"), request.get("messages")]),
        usage_out=usage.output_tokens
        if usage.output_tokens is not None
        else _estimate_tokens(produced),
        cache_read=usage.cache_read,
        cache_write=usage.cache_write,
        response_id=f"{_slug(scenario)}-{index + 1}",
    )
    return 200, formats.render_reply(fmt, reply, model=str(request.get("model", "scripted")))


def _slug(text: str) -> str:
    return "".join(c if c.isalnum() else "_" for c in text)[:40] or "script"
