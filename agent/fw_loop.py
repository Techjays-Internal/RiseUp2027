"""The same agent on Pydantic AI. Tools are typed Python functions (Pydantic validates arguments and asks
the model to retry on bad ones); each delegates to the shared Toolbox so behaviour and guards are identical
to the raw loop. Model calls go through SubAPI via the OpenAI Chat Completions model class."""
from __future__ import annotations

import json
import os
import time
from dataclasses import replace

os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")

from pydantic_ai import Agent, capture_run_messages  # noqa: E402
from pydantic_ai.exceptions import UsageLimitExceeded
from pydantic_ai.capabilities import ProcessHistory
from pydantic_ai.messages import ModelRequest, ModelResponse, ToolReturnPart
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.usage import UsageLimits

from .config import Settings
from .harness import KEEP_RECENT_TOOL_RESULTS, budget_message, completion_issue, retrier_for, shorten_text
from .trace import Tracer


def make_model(settings: Settings, tracer: Tracer | None = None) -> OpenAIChatModel:
    from openai import AsyncOpenAI
    client = AsyncOpenAI(base_url=settings.base_url, api_key=settings.api_key, max_retries=0, timeout=150)
    if tracer is None:
        return OpenAIChatModel(settings.model, provider=OpenAIProvider(openai_client=client))
    retrier = retrier_for(settings, tracer)

    class RetryingModel(OpenAIChatModel):
        """Week 2 harness: transient failures (504/429/5xx/timeouts) are retried with backoff and traced."""

        async def request(self, *args, **kwargs):
            return await retrier.acall(super().request, *args, **kwargs)

    return RetryingModel(settings.model, provider=OpenAIProvider(openai_client=client))


async def shorten_history(messages: list) -> list:
    """Week 2 harness (context): all but the last N tool returns are shortened before each model request.
    Builds new message objects, so the stored history keeps the full results."""
    spots = [(i, j) for i, m in enumerate(messages) if isinstance(m, ModelRequest)
             for j, p in enumerate(m.parts) if isinstance(p, ToolReturnPart) and isinstance(p.content, str)]
    old = spots[:-KEEP_RECENT_TOOL_RESULTS] if len(spots) > KEEP_RECENT_TOOL_RESULTS else []
    if not old:
        return messages
    out = list(messages)
    for i, j in old:
        parts = list(out[i].parts)
        parts[j] = replace(parts[j], content=shorten_text(parts[j].content))
        out[i] = replace(out[i], parts=parts)
    return out


def _build_agent(system: str, toolbox, tracer: Tracer, model) -> Agent:
    agent = Agent(model, instructions=system, retries=2, capabilities=[ProcessHistory(shorten_history)])

    def call(name: str, **args) -> str:
        args = {k: v for k, v in args.items() if v is not None or k in ("key",)}
        raw = json.dumps(args)
        t0 = time.monotonic()
        result = toolbox.dispatch(name, raw)
        tracer.tool_step(name, raw, result, time.monotonic() - t0)
        return result

    @agent.tool_plain
    def find_text(query: str) -> str:
        """Find UI text in the Flutter app by exact l10n key or by visible wording."""
        return call("find_text", query=query)

    @agent.tool_plain
    def key_history(key: str, proposed: str | None = None) -> str:
        """Decision history for a text key and whether a proposed text would revert an earlier decision."""
        return call("key_history", key=key, proposed=proposed)

    @agent.tool_plain
    def search_log(query: str, since: str | None = None, until: str | None = None) -> str:
        """Search the decision log by words (key, text, reason, people). Optional ISO dates."""
        return call("search_log", query=query, since=since, until=until)

    if getattr(toolbox, "read_only", False):
        return agent  # ask mode: read tools only

    @agent.tool_plain
    def propose_change(key: str | None, new_text: str, reason: str, requested_by: str, source_quote: str,
                       confirmed_by: str | None = None, location: str | None = None) -> str:
        """Draft one text change. key=null plus location 'file:line' for hard-coded text. confirmed_by ONLY if
        the notes say that person confirmed/approved; otherwise omit. source_quote copied from the notes."""
        return call("propose_change", key=key, new_text=new_text, reason=reason, requested_by=requested_by,
                    source_quote=source_quote, confirmed_by=confirmed_by, location=location)

    @agent.tool_plain
    def apply_change(proposal_id: str) -> str:
        """Ask the developer to confirm a proposal; applies and records it, or records it as rejected."""
        return call("apply_change", proposal_id=proposal_id)

    return agent


def _trace_model_steps(messages, tracer: Tracer, model_name: str, started: float) -> None:
    prev = started
    for i, m in enumerate(messages):
        if isinstance(m, ModelResponse):
            ts = m.timestamp.timestamp() if m.timestamp else prev
            calls = [p.tool_name for p in m.parts if getattr(p, "part_kind", "") == "tool-call"]
            text = "".join(getattr(p, "content", "") for p in m.parts if getattr(p, "part_kind", "") == "text")
            usage = type("U", (), {"prompt_tokens": m.usage.input_tokens, "completion_tokens": m.usage.output_tokens})
            tracer.model_step(model_name, i, type("R", (), {"usage": usage}), max(ts - prev, 0.0),
                              output=calls or text)
            prev = ts


def run_fw(system: str, user: str, toolbox, tracer: Tracer, settings: Settings, model=None) -> str:
    agent = _build_agent(system, toolbox, tracer, model or make_model(settings, tracer))
    started = time.time()
    with capture_run_messages() as messages:  # so model steps are traced even when the run fails
        try:
            limits = UsageLimits(request_limit=settings.max_steps, total_tokens_limit=settings.max_tokens or None)
            result = agent.run_sync(user, usage_limits=limits)
            issue = completion_issue(toolbox, result.output)
            if issue:  # completion check (Week 3): one reminder, then the developer gate decides
                tracer.guard_step("completion_check", issue)
                result = agent.run_sync(issue, message_history=result.all_messages(), usage_limits=limits)
        except UsageLimitExceeded as e:
            _trace_model_steps(messages, tracer, settings.model, started)
            if "token" in str(e).lower():
                tracer.finish("budget")
                return budget_message(settings)
            tracer.finish("max_steps")
            return f"STOPPED: reached max steps ({settings.max_steps}) before finishing."
        except Exception as e:  # no retries in Week 1; never lose the trace
            _trace_model_steps(messages, tracer, settings.model, started)
            tracer.error_step("model", str(e), time.time() - started)
            tracer.finish("error")
            return f"ERROR: model call failed ({type(e).__name__}: {e}). Changes applied so far are in the log."
    _trace_model_steps(result.all_messages(), tracer, settings.model, started)
    tracer.finish("done")
    return result.output
