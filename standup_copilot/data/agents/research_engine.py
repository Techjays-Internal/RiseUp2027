"""Hand-rolled research agent loop with harness guards.

Guards, in the order they act on each step:
* step budget: ``request.max_steps`` model calls; with ``WARN_AT`` steps left the
  model is told to wrap up and submit;
* repeat guard: an identical tool call (same name and arguments) is refused
  with a message instead of being run again;
* context budget: when the conversation exceeds ``max_context_chars``, the
  oldest tool results are replaced by a short placeholder (the model's own
  calls stay, so it knows what it already looked at);
* citation guard: ``submit_report`` is validated against the archive; invented
  meetings, lines or quotes are sent back for correction, at most
  ``MAX_SUBMIT_ATTEMPTS`` times.
"""
import json
import time
from dataclasses import dataclass
from typing import Any, Literal

from standup_copilot.data.agents.action_parser import parse_action
from standup_copilot.data.agents.loop_support import (
    ModelCallFailed,
    Reply,
    call_model,
    decode_args,
    ms_since,
)
from standup_copilot.data.agents.research_prompts import research_system_prompt
from standup_copilot.data.mappers.openai_tools import function_specs
from standup_copilot.domain.rules.budget import budget_error
from standup_copilot.domain.entities.research import ResearchReport
from standup_copilot.domain.repositories.research_engine import (
    ResearchEngine,
    ResearchOutcome,
    ResearchRequest,
)
from standup_copilot.domain.repositories.tracer import Tracer
from standup_copilot.domain.rules.loop_guard import RepeatGuard
from standup_copilot.domain.usecases.report_validator import (
    SUBMIT_REPORT_TOOL_NAME,
    ReportValidator,
)
from standup_copilot.domain.usecases.toolbox import Toolbox

ToolMode = Literal["native", "text"]

SUBMIT_DESCRIPTION = ("Deliver the final research report. Call exactly once, when your "
                      "investigation is done; every citation is checked against the archive.")
NUDGE = f"Continue investigating with a tool, or call {SUBMIT_REPORT_TOOL_NAME} with your report."
WARN_AT = 2
MAX_SUBMIT_ATTEMPTS = 3
DEFAULT_CONTEXT_CHARS = 60_000
ELIDED = "[older tool result removed to save context; call the tool again if you need it]"


@dataclass(frozen=True)
class _Action:
    name: str
    args: dict | None
    raw_args: str
    call_id: str | None


def _size(messages: list[dict]) -> int:
    return sum(len(json.dumps(m, default=str)) for m in messages)


class RawResearchEngine(ResearchEngine):
    def __init__(self, client: Any, model: str, tool_mode: ToolMode = "native",
                 max_context_chars: int = DEFAULT_CONTEXT_CHARS,
                 max_cost_usd: float | None = None) -> None:
        self._max_cost_usd = max_cost_usd
        self._client = client
        self._model = model
        self._tool_mode = tool_mode
        self._max_context_chars = max_context_chars

    def run(self, request: ResearchRequest, toolbox: Toolbox,
            validator: ReportValidator, tracer: Tracer) -> ResearchOutcome:
        tools = function_specs(toolbox, SUBMIT_REPORT_TOOL_NAME, SUBMIT_DESCRIPTION,
                               validator.schema())
        messages: list[dict] = [
            {"role": "system",
             "content": research_system_prompt(request.today, self._tool_mode, tools)},
            {"role": "user", "content": f"Question: {request.question}"},
        ]
        guard = RepeatGuard()
        failed_submits = 0

        for step in range(1, request.max_steps + 1):
            self._compact(messages, tracer)
            try:
                reply = call_model(self._client, self._model, messages,
                                   tools if self._tool_mode == "native" else None, tracer)
            except ModelCallFailed as e:
                return ResearchOutcome(None, step, str(e))
            over = budget_error(tracer.summary(), self._max_cost_usd)
            if over:
                return ResearchOutcome(None, step, over)

            actions = self._actions(reply)
            messages.append(self._assistant_turn(reply, actions))
            if not actions:
                messages.append({"role": "user", "content": NUDGE})
                continue

            ordered = [a for a in actions if a.name != SUBMIT_REPORT_TOOL_NAME] + [
                a for a in actions if a.name == SUBMIT_REPORT_TOOL_NAME]
            for action in ordered:
                if action.name != SUBMIT_REPORT_TOOL_NAME:
                    messages.append(self._result(action, self._tool(action, toolbox, guard, tracer)))
                    continue
                report, errors = self._submit(action, validator, request, tracer)
                if report is not None:
                    return ResearchOutcome(report, step, None)
                failed_submits += 1
                joined = "; ".join(errors)
                if failed_submits >= MAX_SUBMIT_ATTEMPTS:
                    return ResearchOutcome(None, step, f"report validation failed: {joined}")
                messages.append(self._result(action, json.dumps(
                    {"error": "report rejected, fix and submit again", "problems": errors})))

            left = request.max_steps - step
            if 0 < left <= WARN_AT:
                messages.append({"role": "user", "content": (
                    f"Step budget: {left} step(s) left. Stop investigating and call "
                    f"{SUBMIT_REPORT_TOOL_NAME} now with what you have.")})

        return ResearchOutcome(None, request.max_steps, "max_steps reached")

    # -- context -----------------------------------------------------------

    def _compact(self, messages: list[dict], tracer: Tracer) -> None:
        """Elide the oldest tool results until the conversation fits the budget.
        The system prompt, the question and the latest result are never touched."""
        if _size(messages) <= self._max_context_chars:
            return
        elided = 0
        for m in messages[2:-1]:
            if _size(messages) <= self._max_context_chars:
                break
            is_result = m.get("role") == "tool" or (
                m.get("role") == "user" and str(m.get("content", "")).startswith("TOOL RESULT"))
            if is_result and m.get("content") != ELIDED:
                m["content"] = ELIDED if m.get("role") == "tool" else f"TOOL RESULT: {ELIDED}"
                elided += 1
        if elided:
            tracer.log("tool", "context_compaction", {"elided_results": elided},
                       {"chars_after": _size(messages)})

    # -- actions -----------------------------------------------------------

    def _actions(self, reply: Reply) -> list[_Action]:
        if self._tool_mode == "native" and reply.tool_calls:
            return [_Action(tc.name, decode_args(tc.arguments), str(tc.arguments or ""), tc.id)
                    for tc in reply.tool_calls]
        parsed = parse_action(reply.content)
        if parsed is None:
            return []
        return [_Action(parsed.tool, parsed.args, json.dumps(parsed.args), None)]

    @staticmethod
    def _assistant_turn(reply: Reply, actions: list[_Action]) -> dict:
        turn: dict[str, Any] = {"role": "assistant", "content": reply.content or ""}
        native = [a for a in actions if a.call_id is not None]
        if native:
            turn["tool_calls"] = [
                {"id": a.call_id, "type": "function",
                 "function": {"name": a.name, "arguments": a.raw_args if a.args else "{}"}}
                for a in native]
        return turn

    @staticmethod
    def _result(action: _Action, content: str) -> dict:
        if action.call_id is not None:
            return {"role": "tool", "tool_call_id": action.call_id, "content": content}
        return {"role": "user", "content": f"TOOL RESULT {action.name}: {content}"}

    @staticmethod
    def _tool(action: _Action, toolbox: Toolbox, guard: RepeatGuard, tracer: Tracer) -> str:
        start = time.monotonic()
        if action.args is None:
            result = json.dumps({"error": f"{action.name}: arguments are not valid JSON"})
        elif (refusal := guard.check(action.name, action.args)) is not None:
            result = json.dumps({"error": refusal})
        else:
            result = toolbox.execute(action.name, action.args)
        tracer.log("tool", action.name,
                   action.args if action.args is not None else action.raw_args,
                   result, latency_ms=ms_since(start))
        return result

    @staticmethod
    def _submit(action: _Action, validator: ReportValidator, request: ResearchRequest,
                tracer: Tracer) -> tuple[ResearchReport | None, list[str]]:
        start = time.monotonic()
        if action.args is None:
            report, errors = None, ["arguments are not valid JSON"]
        else:
            report, errors = validator.validate(action.args, request.question)
        tracer.log("submit", SUBMIT_REPORT_TOOL_NAME,
                   action.args if action.args is not None else action.raw_args,
                   "ok" if report is not None else errors,
                   latency_ms=ms_since(start), error="; ".join(errors) or None)
        return report, errors
