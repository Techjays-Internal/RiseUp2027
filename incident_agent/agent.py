"""The agent loop on PydanticAI (AGENT_LOOP=pydantic, the default).

The same agent as incident_agent/loop.py (same prompt, tools and guards), but
the framework runs the loop:

    agent.run()  ->  model call -> validate tool arguments -> run tools -> model call -> ... -> report

What we add on top, as hooks (a "capability" wrapped around every call):
- the trace: latency, tokens, request size, every tool call and result
- shortening old tool results (the whole history is re-sent on every call)
- counting empty replies (PydanticAI itself asks again with "Please return text.")
- the step cap: UsageLimits(request_limit=max_steps), then one forced report with tools off

Returns the same Trace as the raw loop, so run.py and the evals work with either.
"""
import asyncio
import dataclasses
import json
import os
import time
from dataclasses import dataclass, field, replace
from typing import Any, Dict, Literal, Optional

os.environ.setdefault('PYDANTIC_AI_NO_BANNER', '1')

from openai import AsyncOpenAI  # noqa: E402
from pydantic_ai import (Agent, ModelRetry, RunContext, UnexpectedModelBehavior,  # noqa: E402
                         UsageLimitExceeded, capture_run_messages)
from pydantic_ai.capabilities import AbstractCapability, ProcessHistory  # noqa: E402
from pydantic_ai.messages import (ModelMessagesTypeAdapter, ModelRequest, ModelResponse, TextPart,  # noqa: E402
                                 ToolReturnPart)
from pydantic_ai.models.openai import OpenAIChatModel  # noqa: E402
from pydantic_ai.providers.openai import OpenAIProvider  # noqa: E402
from pydantic_ai.usage import UsageLimits  # noqa: E402

from incident_agent.harness import (REPEAT_MESSAGE, REPEAT_STOP, RepeatGuard, ToolOutcome,  # noqa: E402
                                    ToolSettings, call_tool, cost_cap_reached, load_tool_settings,
                                    release_hangs, timeout_message)
from incident_agent.llm import LLMConfig  # noqa: E402
from incident_agent.loop import (FINALISE_PROMPT, FOLLOW_UP_FINALISE_PROMPT, FOLLOW_UP_PROMPT,  # noqa: E402
                                 KEEP_FULL_ROUNDS, MAX_EMPTY_REPLIES, MAX_TOOL_RESULT_CHARS, NO_REPORT, OLD_RESULT_CHARS, SHORTENED_SUFFIX, SYSTEM_PROMPT,
                                 TOOL_GLITCH_PROMPT, Step, Trace, is_tool_glitch)
from incident_agent.tools import Incident  # noqa: E402

__all__ = ['investigate', 'MAX_EMPTY_REPLIES', 'OLD_RESULT_CHARS', 'SHORTENED_SUFFIX']


# ---------------------------------------------------------------- tools
# Each wrapper only gives PydanticAI a typed signature and a docstring (it builds the
# tool schema from them and validates the model's arguments); the work is in tools.py.

@dataclass
class RunDeps:
    """What the tools need during one run: the incident, the harness settings, and each call's outcome
    (keyed by tool_call_id, so the Tracer can put attempts and retries into the trace)."""
    incident: Incident
    settings: ToolSettings
    outcomes: Dict[str, ToolOutcome] = field(default_factory=dict)
    repeats: RepeatGuard = field(default_factory=lambda: RepeatGuard(keep_rounds=KEEP_FULL_ROUNDS))
    repeat_of: Dict[str, int] = field(default_factory=dict)   # tool_call_id -> 2, 3, ... for a repeated call
    stop_cause: Optional[str] = None   # 'cost_cap' or 'loop': the next model call becomes the forced report


def _call(ctx: RunContext[RunDeps], name: str, **arguments) -> Any:
    deps = ctx.deps
    arguments = {k: v for k, v in arguments.items() if v is not None}
    repeat = deps.repeats.check(name, arguments, ctx.run_step)
    if repeat >= 2:   # the same call again: don't run it, say so; the 3rd time ends the investigation
        if ctx.tool_call_id:
            deps.repeat_of[ctx.tool_call_id] = repeat
        if repeat >= REPEAT_STOP:
            deps.stop_cause = 'loop'
        return {'error': REPEAT_MESSAGE.format(tool=name)}   # a result, so it doesn't use the retry budget
    # Retries, backoff and the catch-all come from the harness; the timeout is PydanticAI's tool_timeout.
    outcome = call_tool(deps.incident, name, arguments, replace(deps.settings, timeout=None))
    if ctx.tool_call_id:
        deps.outcomes[ctx.tool_call_id] = outcome
    if outcome.kind == 'ok':
        size = len(json.dumps(outcome.result, ensure_ascii=False, default=str))
        deps.repeats.record_success(name, arguments, ctx.run_step, size > OLD_RESULT_CHARS)
    if outcome.kind == 'bad_call':
        raise ModelRetry(outcome.error)   # the model's call was wrong: it can fix it
    if outcome.kind == 'failed':
        # A broken tool is not the model's mistake: a normal result, so it doesn't use the retry budget.
        return {'error': outcome.error}
    return outcome.result


def query_logs(ctx: RunContext[RunDeps], contains: Optional[str] = None, start: Optional[str] = None,
               end: Optional[str] = None,
               min_severity: Optional[Literal['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL']] = None,
               kind: Optional[Literal['app', 'request']] = None, newest_first: bool = False,
               limit: int = 20) -> Any:
    """Search the production service logs (app log lines and HTTP requests).

    Returns matching entries oldest first (or newest first), the total number of matches,
    and the time windows the logs cover. Use narrow filters: results are capped.

    Args:
        contains: Case-insensitive text to match in the message or request URL. Separate alternatives with '|', e.g. 'broker|redis'.
        start: ISO 8601 UTC start, e.g. 2026-11-25T10:00:00Z
        end: ISO 8601 UTC end
        min_severity: Lowest severity to include.
        kind: 'app' for log lines, 'request' for HTTP requests.
        newest_first: Return the most recent matches first.
        limit: Max entries to return (1-100, default 20).
    """
    return _call(ctx, 'query_logs', contains=contains, start=start, end=end, min_severity=min_severity,
                 kind=kind, newest_first=newest_first, limit=limit)


def get_service_status(ctx: RunContext[RunDeps]) -> Any:
    """The production service: serving revision, commit, instance count, resource settings,
    dependencies, and recent deploys of production and staging."""
    return _call(ctx, 'get_service_status')


def get_queue_status(ctx: RunContext[RunDeps]) -> Any:
    """The Celery task queue right now (at the time of the report): whether the Redis broker is reachable,
    whether each worker responds and its last heartbeat, how many tasks are waiting (by task name), and
    when each task last succeeded or failed."""
    return _call(ctx, 'get_queue_status')


TOOL_FUNCTIONS = [query_logs, get_service_status, get_queue_status]


# ---------------------------------------------------------------- hooks

def _text(response: ModelResponse) -> str:
    return ''.join(p.content for p in response.parts if p.part_kind == 'text')


def _tool_calls(response: ModelResponse) -> list:
    return [p for p in response.parts if p.part_kind == 'tool-call']


def shorten_old_results(messages: list) -> list:
    """Cuts tool results that are KEEP_FULL_ROUNDS or more model replies old (the model has read them)."""
    replies_after = 0
    for message in reversed(messages):
        if isinstance(message, ModelResponse):
            replies_after += 1
        elif isinstance(message, ModelRequest) and replies_after >= KEEP_FULL_ROUNDS:
            for part in message.parts:
                if isinstance(part, ToolReturnPart):
                    text = part.model_response_str()
                    if len(text) > OLD_RESULT_CHARS:
                        part.content = text[:OLD_RESULT_CHARS] + SHORTENED_SUFFIX
    return messages


class Tracer(AbstractCapability):
    """Records every model call and tool call into the trace."""

    def __init__(self, trace: Trace, tool_timeout: Optional[float] = None):
        self.trace = trace
        self.tool_timeout = tool_timeout
        self.finalising = False

    async def wrap_model_request(self, ctx, *, request_context, handler):
        deps = ctx.deps
        if not self.finalising and deps.stop_cause is None and cost_cap_reached(self.trace, deps.settings):
            deps.stop_cause = 'cost_cap'
        if not self.finalising and deps.stop_cause:
            # Over budget or looping: end the investigation; _investigate forces the report (one call, no tools).
            raise UsageLimitExceeded(f'stopped: {deps.stop_cause}')
        self.trace.request_chars += len(ModelMessagesTypeAdapter.dump_json(list(request_context.messages)))
        t0 = time.monotonic()
        response = await handler(request_context)
        ms = int((time.monotonic() - t0) * 1000)
        usage = self.trace.add_usage(response.usage.input_tokens or None, response.usage.output_tokens or None)
        calls = _tool_calls(response)
        detail = {**usage, 'text': _text(response)[:500],
                  'tool_calls': [{'name': c.tool_name, 'arguments': c.args_as_json_str()} for c in calls]}
        if self.finalising:
            detail['finalise'] = True
        elif not calls and not _text(response).strip():
            self.trace.empty_replies += 1
            detail['empty'] = True
        self.trace.steps.append(Step(len(self.trace.steps) + 1, 'model', ms, detail))
        # A call to a tool that doesn't exist never reaches the tool hooks; PydanticAI answers it with
        # an error. Record it as a failed tool step, as the raw loop does.
        known = {f.__name__ for f in TOOL_FUNCTIONS}
        for c in calls:
            if c.tool_name not in known:
                error = f'Unknown tool {c.tool_name!r}. Available: {", ".join(sorted(known))}'
                self.trace.steps.append(Step(len(self.trace.steps) + 1, 'tool', 0, {
                    'name': c.tool_name, 'arguments': c.args_as_json_str(), 'ok': False,
                    'result_chars': len(error), 'result_preview': error, 'total_matches': None}))
        return response

    async def wrap_tool_validate(self, ctx, *, call, tool_def, args, handler):
        # Calls PydanticAI rejects before running them (bad argument types) are failed tool steps too,
        # as in the raw loop; the error itself still goes back to the model.
        try:
            return await handler(args)
        except Exception as exc:
            self.trace.steps.append(Step(len(self.trace.steps) + 1, 'tool', 0, {
                'name': call.tool_name, 'arguments': call.args_as_json_str(), 'ok': False,
                'result_chars': len(str(exc)), 'result_preview': str(exc)[:300], 'total_matches': None}))
            raise

    async def wrap_tool_execute(self, ctx, *, call, tool_def, args, handler):
        t0 = time.monotonic()
        detail = {'name': call.tool_name, 'arguments': call.args_as_json_str(), 'ok': True}
        # Take the step's place now: parallel tools run in threads and finish in any order,
        # but the trace should list them in the order the model asked for them.
        step = Step(len(self.trace.steps) + 1, 'tool', 0, detail)
        self.trace.steps.append(step)
        try:
            result = await handler(args)
            text = json.dumps(result, ensure_ascii=False, default=str)
            detail.update(result_chars=len(text), result_preview=text[:300],
                          total_matches=result.get('total_matches') if isinstance(result, dict) else None)
            if isinstance(result, dict) and set(result) == {'error'}:
                detail['ok'] = False   # the tool failed (harness): returned as a result, see _call
            return result
        except Exception as exc:   # ModelRetry from our tool arrives here wrapped (ToolRetryError); re-raised so
            message = _retry_text(exc)   # PydanticAI sends the error back to the model
            if message.startswith(PYDANTIC_TIMEOUT):
                # PydanticAI's tool_timeout fired. Same words as the raw loop: say what to do next.
                message = timeout_message(call.tool_name, self.tool_timeout)
                detail.update(timed_out=True, attempts=1, retry_errors=[])
                exc = _with_retry_text(exc, message)
            detail.update(ok=False, result_chars=len(message), result_preview=message[:300], total_matches=None)
            raise exc
        finally:
            step.latency_ms = int((time.monotonic() - t0) * 1000)
            if call.tool_call_id in ctx.deps.repeat_of:
                detail['repeat'] = ctx.deps.repeat_of.pop(call.tool_call_id)
            outcome = ctx.deps.outcomes.pop(call.tool_call_id, None) if call.tool_call_id else None
            if outcome is not None:
                detail.update(outcome.trace_fields())
            detail.setdefault('attempts', 1)
            detail.setdefault('timed_out', False)
            detail.setdefault('retry_errors', [])


PYDANTIC_TIMEOUT = 'Timed out after'   # PydanticAI 2.78 toolsets/function.py: ModelRetry(f'Timed out after {t} seconds.')


def _retry_text(exc: Exception) -> str:
    part = getattr(exc, 'tool_retry', None)
    content = getattr(part, 'content', None)
    return content if isinstance(content, str) else str(exc)


def _with_retry_text(exc: Exception, message: str) -> Exception:
    """The same ToolRetryError, with the text the model will see replaced."""
    part = getattr(exc, 'tool_retry', None)
    if part is None or not hasattr(part, 'content'):
        return ModelRetry(message)
    return type(exc)(dataclasses.replace(part, content=message))


def _cap_result(result: Any) -> Any:
    """Same cap as the raw loop: a huge tool result is cut and the model is told to narrow the query."""
    text = json.dumps(result, ensure_ascii=False, default=str)
    if len(text) > MAX_TOOL_RESULT_CHARS:
        return text[:MAX_TOOL_RESULT_CHARS] + ' …[truncated: narrow the query]'
    return result


class CapResults(AbstractCapability):
    async def wrap_tool_execute(self, ctx, *, call, tool_def, args, handler):
        return _cap_result(await handler(args))


# ---------------------------------------------------------------- the run

def _make_model(config: LLMConfig, client: AsyncOpenAI):
    return OpenAIChatModel(config.model, provider=OpenAIProvider(openai_client=client))


def _dump(messages: list) -> str:
    return ModelMessagesTypeAdapter.dump_json(messages).decode()


def _tidy(messages: list) -> list:
    """A conversation that ends on a finished model reply, keeping all the evidence: a trailing request
    with only a prompt (no tool results) is dropped, so is a reply still waiting for its tool results, and
    if tool results are then left unanswered a placeholder reply (NO_REPORT) closes them."""
    messages = list(messages)
    while messages:
        last = messages[-1]
        if isinstance(last, ModelRequest) and not any(isinstance(p, ToolReturnPart) for p in last.parts):
            messages.pop()
        elif isinstance(last, ModelResponse) and _tool_calls(last):
            messages.pop()
        else:
            break
    if messages and isinstance(messages[-1], ModelRequest):
        messages.append(ModelResponse(parts=[TextPart(NO_REPORT)]))
    return messages


def _resume(history: str) -> list:
    """A saved conversation, ready to continue (see _tidy)."""
    return _tidy(ModelMessagesTypeAdapter.validate_json(history))


async def _investigate(config: LLMConfig, incident: Incident, report: Optional[str], max_steps: int,
                       model, tool_settings: ToolSettings, history: Optional[str] = None) -> Trace:
    started = time.monotonic()
    trace = Trace(incident=incident.path.name, backend=config.backend, model=config.model, max_steps=max_steps,
                  started=time.time(), loop='pydantic')
    tracer = Tracer(trace, tool_timeout=tool_settings.timeout)
    deps = RunDeps(incident, tool_settings)
    client = None
    if model is None:
        client = AsyncOpenAI(base_url=config.base_url, api_key=config.api_key, timeout=config.timeout,
                             max_retries=config.max_retries)
        model = _make_model(config, client)
    agent = Agent(model, deps_type=RunDeps, tool_timeout=tool_settings.timeout, instructions=SYSTEM_PROMPT.format(system_map=incident.system_map),
                  tools=TOOL_FUNCTIONS, retries=MAX_EMPTY_REPLIES,
                  capabilities=[ProcessHistory(shorten_old_results), CapResults(), tracer])

    @agent.output_validator
    def is_a_report(output: str) -> str:
        # PydanticAI only re-asks on a literally empty reply; whitespace is not a report either.
        if not output.strip():
            raise ModelRetry('Your reply was empty. Call a tool if you need more evidence, or write the report.')
        # SubAPI glitch: "No such tool available" from the backend, not from our tools (see loop.py).
        if is_tool_glitch(output) and not tracer.finalising:
            trace.tool_glitches += 1
            trace.steps[-1].detail['tool_glitch'] = True
            raise ModelRetry(TOOL_GLITCH_PROMPT)
        return output
    finalise_prompt = FINALISE_PROMPT
    if history is None:
        trace.question = report or incident.report
        prompt, message_history = trace.question, None
    else:   # a follow-up question on a saved session
        trace.kind, trace.question, finalise_prompt = 'follow-up', report or '', FOLLOW_UP_FINALISE_PROMPT
        prompt, message_history = FOLLOW_UP_PROMPT.format(question=trace.question), _resume(history)
    try:
        with capture_run_messages() as messages:
            try:
                result = await agent.run(prompt, deps=deps, message_history=message_history,
                                         usage_limits=UsageLimits(request_limit=max_steps))
                trace.report, trace.stop_reason = result.output, 'answered'
                trace.conversation = _dump(result.all_messages())
            except (UsageLimitExceeded, UnexpectedModelBehavior):
                # Step cap hit, or the model kept failing (empty replies, bad tool calls):
                # like the raw loop, one more call with tools off forces the report.
                tracer.finalising = True
                trace.stop_reason = deps.stop_cause or 'max_steps'
                try:   # exactly one call, like the raw loop; never crash the run or lose the trace
                    result = await agent.run(finalise_prompt, deps=deps, message_history=list(messages),
                                             model_settings={'tool_choice': 'none'},
                                             usage_limits=UsageLimits(request_limit=1))
                    trace.report = result.output
                    trace.conversation = _dump(result.all_messages())
                except (UsageLimitExceeded, UnexpectedModelBehavior):
                    trace.report = ''   # the backend ignored tool_choice='none' or replied empty
                    trace.conversation = _dump(_tidy(list(messages)))   # the evidence, with a placeholder end
    finally:
        release_hangs(incident)
        if client is not None:
            await client.close()
    trace.total_ms = int((time.monotonic() - started) * 1000)
    return trace


def investigate(config: LLMConfig, incident: Incident, report: Optional[str] = None, max_steps: int = 15,
                model=None, tool_settings: Optional[ToolSettings] = None, history: Optional[str] = None) -> Trace:
    """Runs the PydanticAI agent on one incident (``model`` replaces the real model in tests).

    With ``history`` (``trace.conversation`` of an earlier run), ``report`` is a follow-up question and
    the run continues that conversation."""
    return asyncio.run(_investigate(config, incident, report, max_steps, model,
                                    tool_settings or load_tool_settings(), history))
