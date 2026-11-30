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
import json
import os
import time
from typing import Any, Literal, Optional

os.environ.setdefault('PYDANTIC_AI_NO_BANNER', '1')

from openai import AsyncOpenAI  # noqa: E402
from pydantic_ai import (Agent, ModelRetry, RunContext, UnexpectedModelBehavior,  # noqa: E402
                         UsageLimitExceeded, capture_run_messages)
from pydantic_ai.capabilities import AbstractCapability, ProcessHistory  # noqa: E402
from pydantic_ai.messages import ModelMessagesTypeAdapter, ModelRequest, ModelResponse, ToolReturnPart  # noqa: E402
from pydantic_ai.models.openai import OpenAIChatModel  # noqa: E402
from pydantic_ai.providers.openai import OpenAIProvider  # noqa: E402
from pydantic_ai.usage import UsageLimits  # noqa: E402

from incident_agent.llm import LLMConfig  # noqa: E402
from incident_agent.loop import (FINALISE_PROMPT, KEEP_FULL_ROUNDS, MAX_EMPTY_REPLIES,  # noqa: E402
                                 MAX_TOOL_RESULT_CHARS, OLD_RESULT_CHARS, SHORTENED_SUFFIX, SYSTEM_PROMPT,
                                 TOOL_GLITCH_PROMPT, Step, Trace, is_tool_glitch)
from incident_agent.tools import Incident, ToolError, run_tool  # noqa: E402

__all__ = ['investigate', 'MAX_EMPTY_REPLIES', 'OLD_RESULT_CHARS', 'SHORTENED_SUFFIX']


# ---------------------------------------------------------------- tools
# Each wrapper only gives PydanticAI a typed signature and a docstring (it builds the
# tool schema from them and validates the model's arguments); the work is in tools.py.

def _call(ctx: RunContext[Incident], name: str, **arguments) -> Any:
    try:
        return run_tool(ctx.deps, name, {k: v for k, v in arguments.items() if v is not None})
    except ToolError as exc:
        raise ModelRetry(str(exc)) from exc   # the message goes back to the model, which can fix its call


def query_logs(ctx: RunContext[Incident], contains: Optional[str] = None, start: Optional[str] = None,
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


def get_service_status(ctx: RunContext[Incident]) -> Any:
    """The production service: serving revision, commit, instance count, resource settings,
    dependencies, and recent deploys of production and staging."""
    return _call(ctx, 'get_service_status')


def get_queue_status(ctx: RunContext[Incident]) -> Any:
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

    def __init__(self, trace: Trace):
        self.trace = trace
        self.finalising = False

    async def wrap_model_request(self, ctx, *, request_context, handler):
        self.trace.request_chars += len(ModelMessagesTypeAdapter.dump_json(list(request_context.messages)))
        t0 = time.monotonic()
        response = await handler(request_context)
        ms = int((time.monotonic() - t0) * 1000)
        usage = {'input_tokens': response.usage.input_tokens or None,
                 'output_tokens': response.usage.output_tokens or None}
        self.trace.input_tokens += usage['input_tokens'] or 0
        self.trace.output_tokens += usage['output_tokens'] or 0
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
            return result
        except Exception as exc:   # ModelRetry from our tool arrives here wrapped (ToolRetryError); re-raised so
            detail.update(ok=False, result_chars=len(str(exc)),   # PydanticAI sends the error back to the model
                          result_preview=str(exc)[:300], total_matches=None)
            raise
        finally:
            step.latency_ms = int((time.monotonic() - t0) * 1000)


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


async def _investigate(config: LLMConfig, incident: Incident, report: Optional[str], max_steps: int,
                       model) -> Trace:
    started = time.monotonic()
    trace = Trace(incident=incident.path.name, backend=config.backend, model=config.model, max_steps=max_steps,
                  started=time.time(), loop='pydantic')
    tracer = Tracer(trace)
    client = None
    if model is None:
        client = AsyncOpenAI(base_url=config.base_url, api_key=config.api_key, timeout=config.timeout,
                             max_retries=config.max_retries)
        model = _make_model(config, client)
    agent = Agent(model, deps_type=Incident, instructions=SYSTEM_PROMPT.format(system_map=incident.system_map),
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
    try:
        with capture_run_messages() as messages:
            try:
                result = await agent.run(report or incident.report, deps=incident,
                                         usage_limits=UsageLimits(request_limit=max_steps))
                trace.report, trace.stop_reason = result.output, 'answered'
            except (UsageLimitExceeded, UnexpectedModelBehavior):
                # Step cap hit, or the model kept failing (empty replies, bad tool calls):
                # like the raw loop, one more call with tools off forces the report.
                tracer.finalising = True
                trace.stop_reason = 'max_steps'
                try:   # exactly one call, like the raw loop; never crash the run or lose the trace
                    result = await agent.run(FINALISE_PROMPT, deps=incident, message_history=list(messages),
                                             model_settings={'tool_choice': 'none'},
                                             usage_limits=UsageLimits(request_limit=1))
                    trace.report = result.output
                except (UsageLimitExceeded, UnexpectedModelBehavior):
                    trace.report = ''   # the backend ignored tool_choice='none' or replied empty
    finally:
        if client is not None:
            await client.close()
    trace.total_ms = int((time.monotonic() - started) * 1000)
    return trace


def investigate(config: LLMConfig, incident: Incident, report: Optional[str] = None, max_steps: int = 15,
                model=None) -> Trace:
    """Runs the PydanticAI agent on one incident (``model`` replaces the real model in tests)."""
    return asyncio.run(_investigate(config, incident, report, max_steps, model))
