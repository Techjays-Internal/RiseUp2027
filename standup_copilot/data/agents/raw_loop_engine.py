"""Hand-rolled agent loop over an OpenAI-compatible chat completions client."""
import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

import openai

from standup_copilot.data.agents.action_parser import parse_action
from standup_copilot.data.agents.model_errors import model_failure
from standup_copilot.data.agents.prompts import system_prompt
from standup_copilot.data.mappers.openai_tools import to_openai_tools
from standup_copilot.domain.entities.extraction import Extraction
from standup_copilot.domain.repositories.agent_engine import (
    AgentEngine,
    AgentOutcome,
    AgentRequest,
)
from standup_copilot.domain.repositories.tracer import Tracer
from standup_copilot.domain.usecases.submission_validator import (
    SUBMIT_TOOL_NAME,
    SubmissionValidator,
)
from standup_copilot.domain.usecases.toolbox import Toolbox

ToolMode = Literal["native", "text"]
ToolMapper = Callable[[Toolbox, SubmissionValidator], list[dict]]

NUDGE = f"Call {SUBMIT_TOOL_NAME} with your result."
MAX_SUBMIT_ATTEMPTS = 2


@dataclass(frozen=True)
class _Action:
    name: str
    args: dict | None  # None when the model's arguments were not valid JSON
    raw_args: str
    call_id: str | None  # set for native tool calls; None for actions parsed from text


@dataclass(frozen=True)
class _ToolCall:
    id: str
    name: str
    arguments: Any


@dataclass(frozen=True)
class _Reply:
    """A model reply normalised from the SDK response shape."""
    content: str | None
    tool_calls: list[_ToolCall]


class _ModelCallFailed(Exception):
    """Carries the finished ``AgentOutcome.error`` text (outage or model error)."""


def _normalise(response: Any) -> _Reply:
    """Read every field the loop needs; raises on any malformed shape."""
    message = response.choices[0].message
    content = message.content
    if content is not None and not isinstance(content, str):
        raise TypeError(f"message content is {type(content).__name__}, not str")
    calls = [
        _ToolCall(str(tc.id), str(tc.function.name), tc.function.arguments)
        for tc in (message.tool_calls or [])
    ]
    return _Reply(content, calls)


def _ms_since(start: float) -> int:
    return int((time.monotonic() - start) * 1000)


def _decode_args(raw: Any) -> dict | None:
    if raw is None or raw == "":
        return {}
    try:
        args = json.loads(raw)
    except (TypeError, ValueError):
        return None
    return args if isinstance(args, dict) else None


def _echo_args(action: _Action) -> str:
    """Arguments to echo in the assistant turn: the model's own string only when
    it is a JSON object, else "{}" (strict gateways 400 on invalid JSON)."""
    return action.raw_args if action.args else "{}"


class RawLoopEngine(AgentEngine):
    def __init__(
        self,
        client: Any,
        model: str,
        tool_mode: ToolMode,
        mapper: ToolMapper = to_openai_tools,
    ) -> None:
        self._client = client
        self._model = model
        self._tool_mode = tool_mode
        self._mapper = mapper

    def run(
        self,
        request: AgentRequest,
        toolbox: Toolbox,
        validator: SubmissionValidator,
        tracer: Tracer,
    ) -> AgentOutcome:
        tools = self._mapper(toolbox, validator)
        messages: list[dict] = [
            {"role": "system", "content": system_prompt(self._tool_mode, tools)},
            {
                "role": "user",
                "content": f"Meeting date: {request.meeting_date.isoformat()}"
                f"\n\nTranscript:\n{request.transcript}",
            },
        ]
        failed_submits = 0

        for step in range(1, request.max_steps + 1):
            try:
                message = self._call_model(
                    messages, tools if self._tool_mode == "native" else None, tracer
                )
            except _ModelCallFailed as e:
                return AgentOutcome(None, step, str(e))

            actions = self._actions(message)
            messages.append(self._assistant_turn(message, actions))
            if not actions:
                messages.append({"role": "user", "content": NUDGE})
                continue

            # Run ordinary tools first (in order), then any submits.
            ordered = [a for a in actions if a.name != SUBMIT_TOOL_NAME] + [
                a for a in actions if a.name == SUBMIT_TOOL_NAME
            ]
            for action in ordered:
                if action.name != SUBMIT_TOOL_NAME:
                    result = self._run_tool(action, toolbox, tracer)
                    messages.append(self._result_message(action, result))
                    continue
                extraction, errors = self._submit(action, validator, request, tracer)
                if extraction is not None:
                    return AgentOutcome(extraction, step, None)
                failed_submits += 1
                joined = "; ".join(errors)
                if failed_submits >= MAX_SUBMIT_ATTEMPTS:
                    return AgentOutcome(None, step, f"submit validation failed: {joined}")
                messages.append(self._result_message(action, joined))

        return AgentOutcome(None, request.max_steps, "max_steps reached")

    # -- model -------------------------------------------------------------

    def _call_model(
        self, messages: list[dict], tools: list[dict] | None, tracer: Tracer
    ) -> _Reply:
        kwargs: dict[str, Any] = {"model": self._model, "messages": messages}
        if tools:
            kwargs["tools"] = tools
        trace_input = {"n_messages": len(messages), "last_message": messages[-1]}
        start = time.monotonic()
        try:
            response = self._client.chat.completions.create(**kwargs)
            message = _normalise(response)
        except openai.APIError as e:
            detail = f"{type(e).__name__}: {e}"
            tracer.log("error", "model", trace_input, None,
                       latency_ms=_ms_since(start), error=detail)
            raise _ModelCallFailed(model_failure(e, detail)) from e
        except (AttributeError, IndexError, KeyError, TypeError, ValueError) as e:
            detail = f"malformed response: {type(e).__name__}: {e}"
            tracer.log("error", "model", trace_input, None,
                       latency_ms=_ms_since(start), error=detail)
            raise _ModelCallFailed(model_failure(e, detail)) from e
        except Exception as e:  # e.g. a raw transport error: never raise out of run()
            detail = f"{type(e).__name__}: {e}"
            tracer.log("error", "model", trace_input, None,
                       latency_ms=_ms_since(start), error=detail)
            raise _ModelCallFailed(model_failure(e, detail)) from e

        usage = getattr(response, "usage", None)
        tracer.log(
            "model", self._model, trace_input,
            {
                "content": message.content,
                "tool_calls": [
                    {"name": tc.name, "arguments": tc.arguments} for tc in message.tool_calls
                ],
            },
            tokens_in=getattr(usage, "prompt_tokens", None),
            tokens_out=getattr(usage, "completion_tokens", None),
            latency_ms=_ms_since(start),
        )
        return message

    # -- actions -----------------------------------------------------------

    def _actions(self, message: _Reply) -> list[_Action]:
        if self._tool_mode == "native" and message.tool_calls:
            return [
                _Action(tc.name, _decode_args(tc.arguments), str(tc.arguments or ""), tc.id)
                for tc in message.tool_calls
            ]
        parsed = parse_action(message.content)
        if parsed is None:
            return []
        return [_Action(parsed.tool, parsed.args, json.dumps(parsed.args), None)]

    def _assistant_turn(self, message: _Reply, actions: list[_Action]) -> dict:
        """A minimal plain dict: SubAPI rejects echoed SDK message objects."""
        turn: dict[str, Any] = {"role": "assistant", "content": message.content or ""}
        native_calls = [a for a in actions if a.call_id is not None]
        if native_calls:
            turn["tool_calls"] = [
                {"id": a.call_id, "type": "function",
                 "function": {"name": a.name, "arguments": _echo_args(a)}}
                for a in native_calls
            ]
        return turn

    @staticmethod
    def _result_message(action: _Action, content: str) -> dict:
        if action.call_id is not None:
            return {"role": "tool", "tool_call_id": action.call_id, "content": content}
        return {"role": "user", "content": f"TOOL RESULT {action.name}: {content}"}

    @staticmethod
    def _run_tool(action: _Action, toolbox: Toolbox, tracer: Tracer) -> str:
        start = time.monotonic()
        if action.args is None:
            result = json.dumps({"error": f"{action.name}: arguments are not valid JSON"})
        else:
            result = toolbox.execute(action.name, action.args)
        tracer.log("tool", action.name,
                   action.args if action.args is not None else action.raw_args,
                   result, latency_ms=_ms_since(start))
        return result

    @staticmethod
    def _submit(
        action: _Action,
        validator: SubmissionValidator,
        request: AgentRequest,
        tracer: Tracer,
    ) -> tuple[Extraction | None, list[str]]:
        start = time.monotonic()
        if action.args is None:
            extraction, errors = None, ["arguments are not valid JSON"]
        else:
            extraction, errors = validator.validate(action.args, request.transcript)
        tracer.log(
            "submit", SUBMIT_TOOL_NAME,
            action.args if action.args is not None else action.raw_args,
            "ok" if extraction is not None else errors,
            latency_ms=_ms_since(start),
            error="; ".join(errors) or None,
        )
        return extraction, errors
