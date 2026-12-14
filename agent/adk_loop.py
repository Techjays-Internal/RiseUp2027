"""Week 2 spike: the same agent on Google ADK (Agent Development Kit).

Same tools, same Toolbox guards as the raw loop and Pydantic AI. What ADK changes:
- the developer gate uses ADK's *tool confirmation*: apply_change asks for confirmation, the run pauses and
  emits an `adk_request_confirmation` event, and we resume it with the developer's answer;
- tracing uses ADK's before/after model callbacks;
- models go through ADK's LiteLlm wrapper to SubAPI (OpenAI-compatible).

Install with `uv sync --extra adk`.
"""
from __future__ import annotations

import asyncio
import json
import os
import time

# LiteLLM downloads a model price list from GitHub on import unless told not to: keep everything local.
os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")

from google.adk.agents import LlmAgent  # noqa: E402
from google.adk.apps import App, ResumabilityConfig  # noqa: E402
from google.adk.runners import Runner  # noqa: E402
from google.adk.sessions import InMemorySessionService  # noqa: E402
from google.adk.tools.tool_context import ToolContext  # noqa: E402
from google.genai import types  # noqa: E402

from .config import Settings  # noqa: E402
from .harness import (KEEP_RECENT_TOOL_RESULTS, budget_message, completion_issue, over_budget,  # noqa: E402
                      retrier_for, shorten_text)
from .repo_text import check_arb_change  # noqa: E402
from .trace import Tracer  # noqa: E402

CONFIRM = "adk_request_confirmation"


class StepLimit(Exception):
    pass


class BudgetLimit(Exception):
    pass


def make_model(settings: Settings, tracer: Tracer | None = None):
    from google.adk.models.lite_llm import LiteLlm, LiteLLMClient

    class SubApiClient(LiteLLMClient):
        """LiteLLM drops `content` from assistant messages that only carry tool calls; SubAPI requires the
        field, so send an empty string instead (found in the spike; see DECISIONS.md)."""

        async def acompletion(self, model, messages, tools, **kwargs):
            for m in messages:
                if m.get("role") == "assistant" and not m.get("content"):
                    m["content"] = ""
            call = super().acompletion
            if retrier is None:
                return await call(model=model, messages=messages, tools=tools, **kwargs)
            return await retrier.acall(call, model=model, messages=messages, tools=tools, **kwargs)

    retrier = retrier_for(settings, tracer) if tracer is not None else None
    return LiteLlm(llm_client=SubApiClient(), model=f"openai/{settings.model}", api_base=settings.base_url,
                   api_key=settings.api_key, timeout=150)


def shorten_contents(contents: list) -> list:
    """Week 2 harness (context): all but the last N function responses are shortened in the model request.
    Returns new Content objects so ADK's stored session events keep the full results."""
    spots = [(i, j) for i, c in enumerate(contents) for j, p in enumerate(c.parts or []) if p.function_response]
    old = spots[:-KEEP_RECENT_TOOL_RESULTS] if len(spots) > KEEP_RECENT_TOOL_RESULTS else []
    if not old:
        return contents
    out = list(contents)
    for i, j in old:
        parts = list(out[i].parts)
        fr = parts[j].function_response
        response = {k: shorten_text(v) if isinstance(v, str) else v for k, v in (fr.response or {}).items()}
        parts[j] = types.Part(function_response=types.FunctionResponse(id=fr.id, name=fr.name, response=response))
        out[i] = types.Content(role=out[i].role, parts=parts)
    return out


def _build_agent(system: str, toolbox, tracer: Tracer, model, settings: Settings, answers: dict) -> LlmAgent:
    max_steps = settings.max_steps
    def call(name: str, **args) -> str:
        args = {k: v for k, v in args.items() if v is not None or k in ("key",)}
        raw = json.dumps(args)
        t0 = time.monotonic()
        result = toolbox.dispatch(name, raw)
        tracer.tool_step(name, raw, result, time.monotonic() - t0)
        return result

    def find_text(query: str) -> str:
        """Find UI text in the Flutter app by exact l10n key or by visible wording."""
        return call("find_text", query=query)

    def key_history(key: str, proposed: str | None = None) -> str:
        """Decision history for a text key and whether a proposed text would revert an earlier decision."""
        return call("key_history", key=key, proposed=proposed)

    def search_log(query: str, since: str | None = None, until: str | None = None) -> str:
        """Search the decision log by words (key, text, reason, people). Optional ISO dates."""
        return call("search_log", query=query, since=since, until=until)

    def propose_change(key: str | None, new_text: str, reason: str, requested_by: str, source_quote: str,
                       confirmed_by: str | None = None, location: str | None = None) -> str:
        """Draft one text change. key=null plus location 'file:line' for hard-coded text. confirmed_by ONLY if
        the notes say that person confirmed/approved; otherwise omit. source_quote copied from the notes."""
        return call("propose_change", key=key, new_text=new_text, reason=reason, requested_by=requested_by,
                    source_quote=source_quote, confirmed_by=confirmed_by, location=location)

    def apply_change(proposal_id: str, tool_context: ToolContext) -> str:
        """Ask the developer to confirm a proposal; applies and records it, or records it as rejected."""
        p = toolbox.proposals.get(proposal_id)
        gated = bool(p) and p["key"] is not None and not p.get("decision_id")
        if gated:
            try:
                check_arb_change(toolbox.s.app_dir, p["key"], p["new_text"])  # never ask about an unsafe edit
            except ValueError:
                gated = False  # the Toolbox returns the actionable error without asking
        if gated:
            conf = tool_context.tool_confirmation
            if conf is None:  # first pass: pause the run and ask the developer (ADK tool confirmation)
                tool_context.request_confirmation(hint=f"Apply {proposal_id}: {p['key']} -> {p['new_text']!r}?",
                                                  payload={"proposal_id": proposal_id})
                tracer.tool_step("apply_change", json.dumps({"proposal_id": proposal_id}),
                                 "PAUSED: waiting for the developer (ADK tool confirmation)", 0.0)
                return "Waiting for the developer to approve or reject."
            answers[proposal_id] = bool(conf.confirmed)
        return call("apply_change", proposal_id=proposal_id)

    started: dict = {}

    def before_model(callback_context, llm_request):
        if tracer._s["model_calls"] >= max_steps:
            raise StepLimit()
        if over_budget(tracer, settings):
            raise BudgetLimit()
        llm_request.contents = shorten_contents(llm_request.contents)
        started["t"], started["n"] = time.monotonic(), len(llm_request.contents)
        return None

    def after_model(callback_context, llm_response):
        u = llm_response.usage_metadata
        usage = type("U", (), {"prompt_tokens": getattr(u, "prompt_token_count", 0) or 0,
                               "completion_tokens": getattr(u, "candidates_token_count", 0) or 0})
        parts = llm_response.content.parts if llm_response.content and llm_response.content.parts else []
        calls = [p.function_call.name for p in parts if p.function_call]
        text = "".join(p.text or "" for p in parts if not p.function_call)
        tracer.model_step(settings.model, started.get("n", 0), type("R", (), {"usage": usage}),
                          time.monotonic() - started.get("t", time.monotonic()), output=calls or text)
        return None

    tools = [find_text, key_history, search_log]
    if not getattr(toolbox, "read_only", False):
        tools += [propose_change, apply_change]
    # A callable instruction skips ADK's {placeholder} templating (our prompts mention {name}).
    return LlmAgent(name="cra", model=model, instruction=lambda _ctx: system, tools=tools,
                    before_model_callback=before_model, after_model_callback=after_model)


def _caused_by(e: BaseException, kind: type) -> bool:
    seen = set()
    while e is not None and id(e) not in seen:
        if isinstance(e, kind) or any(isinstance(x, kind) for x in getattr(e, "exceptions", ())):
            return True
        seen.add(id(e))
        e = e.__cause__ or e.__context__
    return False


async def _run(agent: LlmAgent, user: str, toolbox, ask, tracer=None) -> str:
    sessions = InMemorySessionService()
    session = await sessions.create_session(app_name="cra", user_id="developer")
    # Resumable, or ADK does not stop at a confirmation request: it carries on calling the model.
    app = App(name="cra", root_agent=agent, resumability_config=ResumabilityConfig(is_resumable=True))
    runner = Runner(app=app, session_service=sessions)
    message = types.Content(role="user", parts=[types.Part(text=user)])
    final, invocation_id, nudged = "", None, False
    while message is not None:
        pending = []
        async for ev in runner.run_async(user_id="developer", session_id=session.id, new_message=message,
                                         invocation_id=invocation_id):
            confirms = [fc for fc in ev.get_function_calls() if fc.name == CONFIRM]
            if confirms:
                pending += confirms
                invocation_id = ev.invocation_id
            if ev.is_final_response() and ev.content and ev.content.parts:
                final = "".join(p.text or "" for p in ev.content.parts) or final
        message = None
        if pending:  # the run paused on the gate: ask the developer, then resume with their answers
            parts = []
            for fc in pending:
                pid = (fc.args or {}).get("originalFunctionCall", {}).get("args", {}).get("proposal_id")
                ok = ask(toolbox.proposals.get(pid))
                parts.append(types.Part(function_response=types.FunctionResponse(
                    id=fc.id, name=CONFIRM, response={"confirmed": ok})))
            message = types.Content(role="user", parts=parts)
        elif not nudged and (issue := completion_issue(toolbox, final)):  # completion check (Week 3)
            nudged, invocation_id = True, None
            if tracer is not None:
                tracer.guard_step("completion_check", issue)
            message = types.Content(role="user", parts=[types.Part(text=issue)])
    return final


def run_adk(system: str, user: str, toolbox, tracer: Tracer, settings: Settings, model=None) -> str:
    answers: dict[str, bool] = {}
    original = getattr(toolbox, "confirmer", None)

    def ask(p) -> bool:
        if p is None or original is None:
            return False
        try:
            return bool(original(p))
        except Exception:  # e.g. no terminal for the prompt: treat as "no", like the Toolbox does
            return False

    if original is not None:  # the Toolbox now reads the answer ADK's confirmation already collected
        toolbox.confirmer = lambda p: answers.pop(p["proposal_id"], False)
    agent = _build_agent(system, toolbox, tracer, model or make_model(settings, tracer), settings, answers)
    t0 = time.monotonic()
    try:
        out = asyncio.run(_run(agent, user, toolbox, ask, tracer))
    except Exception as e:
        if _caused_by(e, BudgetLimit):
            tracer.finish("budget")
            return budget_message(settings)
        if _caused_by(e, StepLimit):
            tracer.finish("max_steps")
            return f"STOPPED: reached max steps ({settings.max_steps}) before finishing."
        tracer.error_step("model", f"{type(e).__name__}: {e}", time.monotonic() - t0)
        tracer.finish("error")
        return f"ERROR: model call failed ({type(e).__name__}: {e}). Changes applied so far are in the log."
    finally:
        if original is not None:
            toolbox.confirmer = original
    tracer.finish("done")
    return out
