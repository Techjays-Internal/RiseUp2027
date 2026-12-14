"""The three steps of one agent run, shared by the raw loop and the LangGraph graph.

Each step takes the run state and returns the keys it changes, so the raw loop can apply
them with dict.update and LangGraph can use them as nodes unchanged.
"""

from __future__ import annotations

import datetime as dt
import json
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, TypedDict

from agent import context, guards
from agent.llm import Model, ModelError
from agent.output import AnswerError, apply_guardrails, extract_json, validate
from agent.prompts import REPAIR_MESSAGE, system_prompt
from agent.sky import sky_for
from agent.store import Store, default_store
from agent.tools import TOOL_SCHEMAS, ToolContext, run_tool
from agent.trace import Tracer, elapsed_ms

log = logging.getLogger(__name__)

MAX_REPAIRS = 1


class RunState(TypedDict, total=False):
    """Everything one run carries from step to step.

    Attributes:
        question: The user's question.
        system: The system prompt, with the asking day filled in.
        messages: The conversation so far, in the Anthropic message shape.
        turn: How many model calls have been made.
        last: The ModelTurn of the latest model call.
        forecasts: Every successful get_forecast result, keyed by its date, in call order;
            the guardrails check each day of the answer against the one for its date.
        repairs: How many repair turns have been used.
        answer: The final answer, once there is one.
        notes: What the guardrails changed in the answer.
        error: Why the run stopped early, if it did.
        ended_by: One of guards.STOP_KINDS; None until the run ends.
        done: True once the run should end.
    """

    question: str
    system: str
    messages: list[dict]
    turn: int
    last: Any  # ModelTurn of the latest model call
    forecasts: dict[str, dict]  # successful get_forecast results by date, in call order
    repairs: int
    answer: dict | None
    notes: list[str]
    error: str | None
    ended_by: str | None
    done: bool


@dataclass
class AgentResult:
    """The outcome of one run, as both engines return it.

    Attributes:
        answer: The final answer (an error answer when the run failed).
        guardrail_notes: What the guardrails changed in the answer.
        error: Why the run stopped early, or None.
        ended_by: How the run ended, such as "answer" or "turn_cap".
        run_id: The trace's run id.
        trace_path: Path of the trace file, or None when no file was written.
        totals: Call counts, tokens, cost and timings from the tracer.
        tool_sequence: Names of the tools called, in order.
        engine: "raw" or "graph".
        model: Name of the model that was used.
        as_of: The asking day.
        question: The user's question.
        llm_calls: One usage record per model call, for the LlmCall table.
    """

    answer: dict
    guardrail_notes: list[str]
    error: str | None
    ended_by: str | None
    run_id: str
    trace_path: str | None
    totals: dict
    tool_sequence: list[str]
    engine: str
    model: str
    as_of: dt.date
    question: str
    llm_calls: list[dict] = field(default_factory=list)


def initial_state(question: str, system: str) -> RunState:
    """The state a run starts from: the question as the only message.

    Args:
        question: The user's question.
        system: The system prompt for the run.

    Returns:
        A fresh RunState with every key set.
    """
    return RunState(
        question=question,
        system=system,
        messages=[{"role": "user", "content": question}],
        turn=0,
        last=None,
        forecasts={},
        repairs=0,
        answer=None,
        notes=[],
        error=None,
        ended_by=None,
        done=False,
    )


def start_run(
    engine: str,
    question: str,
    as_of: dt.date,
    model: Model,
    store: Store | None,
    echo: bool,
    runs_dir: Path | Literal["default"] | None,
    on_event: Callable[[dict], None] | None = None,
) -> tuple[ToolContext, Tracer, RunState]:
    """Set up one run: the tool context, the tracer and the starting state.

    The tracer records run_start when it is built; the question is recorded right after.

    Args:
        engine: "raw" or "graph", recorded in the trace.
        question: The user's question.
        as_of: The asking day; tools see only what was known on it.
        model: The model that drives the run; its name is recorded in the trace.
        store: Where the tools read data; None uses `default_store()`.
        echo: Print a readable trace line per step to stderr.
        runs_dir: Folder for the trace file, None to write no file, or "default" to use
            the tracer's own default folder.
        on_event: Passed to the tracer: called with each trace event as it happens.

    Returns:
        The tool context, the tracer and the initial run state.
    """
    store = store or default_store()
    ctx = ToolContext(store=store, as_of=as_of)
    tracer = Tracer(
        engine,
        model.name,
        as_of,
        echo=echo,
        on_event=on_event,
        **({} if runs_dir == "default" else {"runs_dir": runs_dir}),
    )
    tracer.emit("question", text=question)
    log.info(
        "run %s start engine=%s model=%s as_of=%s question=%r",
        tracer.run_id,
        engine,
        model.name,
        as_of,
        question[:120],
    )
    return ctx, tracer, initial_state(question, system_prompt(as_of))


def _stop(error: str, kind: str) -> dict[str, Any]:
    """State update that ends the run with an error answer and names the stop kind.

    Raises:
        ValueError: The kind is not one of `guards.STOP_KINDS`.
    """
    if kind not in guards.STOP_KINDS:
        raise ValueError(f"unknown stop kind {kind!r}")
    answer = {"status": "error", "reason": error}
    return {"done": True, "error": error, "ended_by": kind, "answer": answer}


def call_model(state: RunState, model: Model, tracer: Tracer) -> dict[str, Any]:
    """Ask the model for its next turn and add the reply to the conversation.

    Ends the run when a run limit in `tracer.limits` (turns, input
    tokens, estimated cost or wall time) is reached, the model call
    fails, the model refuses or it runs out of output tokens. Also
    ends it, before any call runs, when the reply's tool calls would
    pass the tool-call limit or repeat one call a third time. Past
    the context cap the model gets a trimmed copy (design 6.3.6).

    Args:
        state: The current run state.
        model: The model to call.
        tracer: Records the call.

    Returns:
        The state keys this step changes.
    """
    turn = state["turn"] + 1
    wall_s = elapsed_ms(tracer.start) / 1000
    stop = guards.check_before_call(tracer.limits, turn, tracer.totals, wall_s)
    if stop:
        kind, error = stop
        log.warning("run %s %s: %s", tracer.run_id, kind, error)
        return {"turn": turn, **_stop(error, kind)}
    cap = tracer.limits.context_cap_chars  # trim outside the try: it reads run_tools' own JSON
    sent, chars, trimmed = context.trim(state["system"], state["messages"], cap)
    try:
        mt = model.respond(state["system"], sent, TOOL_SCHEMAS)
    except ModelError as exc:
        tracer.emit("model_error", turn=turn, error=str(exc))
        log.error("model call failed on turn %d: %s", turn, exc)
        return {"turn": turn, **_stop(str(exc), "model_error")}
    except Exception as exc:  # an adapter bug must end the run with an answer, not crash it
        tracer.emit("model_error", turn=turn, error=f"{type(exc).__name__}: {exc}")
        log.exception("model call crashed on turn %d", turn)
        return {"turn": turn, **_stop("the model call failed unexpectedly", "model_error")}
    tracer.model_call(turn, mt, chars, trimmed, (state["system"], sent, TOOL_SCHEMAS, model.name))
    messages = state["messages"] + [{"role": "assistant", "content": mt.raw_content}]
    update: dict[str, Any] = {"turn": turn, "last": mt, "messages": messages}
    log.debug(
        "turn %d %s stop=%s tools=%s tokens in=%d out=%d",
        turn,
        mt.model,
        mt.stop_reason,
        [c["name"] for c in mt.tool_calls],
        mt.input_tokens,
        mt.output_tokens,
    )
    if mt.stop_reason == "refusal":
        log.warning("the model refused on turn %d", turn)
        refused = {"status": "refused", "reason": "the model declined to answer"}
        update.update(done=True, ended_by="refusal", answer=refused)
    elif mt.stop_reason == "max_tokens":
        log.warning("the model ran out of output tokens on turn %d", turn)
        update.update(_stop("the model ran out of output tokens", "max_tokens"))
    elif stop := guards.check_after_reply(
        tracer.limits, tracer.totals, state["messages"], mt.tool_calls
    ):
        log.warning("run %s %s: %s", tracer.run_id, *stop)
        update.update(_stop(stop[1], stop[0]))
    return update


def run_tools(state: RunState, ctx: ToolContext, tracer: Tracer) -> dict[str, Any]:
    """Run every tool call of the latest model turn and send back the results.

    A call already made with the same arguments does not run again;
    the model gets a repeat error that points to the earlier result.

    Args:
        state: The current run state; its `last` turn holds the tool calls.
        ctx: The tool context (store and asking day).
        tracer: Records each call.

    Returns:
        The state keys this step changes: the messages with the tool results appended,
        and every get_forecast result that succeeded, keyed by its date.
    """
    results, forecasts = [], dict(state["forecasts"])
    calls = state["last"].tool_calls
    # The last message is this reply, so earlier calls come before it.
    for call, count in zip(calls, guards.call_counts(state["messages"][:-1], calls), strict=True):
        if count > 1:
            result, is_error, latency = guards.repeat_error(call["name"]), True, 0.0
        else:
            result, is_error, latency = run_tool(ctx, call["name"], call["input"])
        tracer.tool_call(call["name"], call["input"], result, is_error, latency, ran=count == 1)
        if call["name"] == "get_forecast" and not is_error:
            forecasts[result["date"]] = result
        results.append(
            {
                "type": "tool_result",
                "tool_use_id": call["id"],
                "content": json.dumps(result),
                "is_error": is_error,
            }
        )
    return {
        "messages": state["messages"] + [{"role": "user", "content": results}],
        "forecasts": forecasts,
    }


def finalize(state: RunState, tracer: Tracer) -> dict[str, Any]:
    """Parse and check the model's answer, apply the guardrails and add each day's kind of day.

    An unusable answer gets one repair turn; after that the run stops with an error. So
    does a failure in the guardrails or the sky step, for example a malformed tool value.

    Args:
        state: The current run state; its `last` turn holds the answer text.
        tracer: Records repairs and guardrail notes.

    Returns:
        The state keys this step changes.
    """
    try:
        answer = validate(extract_json(state["last"].text))
    except AnswerError as exc:
        if state["repairs"] >= MAX_REPAIRS:
            log.error("no usable answer after a repair turn: %s", exc)
            return _stop(f"no usable answer after a repair turn: {exc}", "bad_answer")
        tracer.emit("repair", problem=str(exc))
        log.warning("answer unusable, asking for a repair: %s", exc)
        repair = {"role": "user", "content": REPAIR_MESSAGE.format(problem=exc)}
        return {"repairs": state["repairs"] + 1, "messages": state["messages"] + [repair]}
    try:
        answer, notes = apply_guardrails(answer, state["forecasts"])
        for note in notes:
            tracer.emit("guardrail", note=note)
            log.info("guardrail: %s", note)
        if answer["status"] == "ok":
            for day in answer["days"]:
                day["sky"] = sky_for(day, state["forecasts"][day["date"]])
    except Exception as exc:  # bad tool data must end the run with an answer, not crash it
        tracer.emit("internal_error", error=f"{type(exc).__name__}: {exc}")
        log.exception("guardrails or sky step failed")
        return _stop("the answer could not be checked against the tool data", "internal_error")
    return {"done": True, "ended_by": "answer", "answer": answer, "notes": notes}


def next_step(state: RunState) -> str:
    """Where to go after a model call.

    Args:
        state: The run state after the model call.

    Returns:
        "end", "tools", "model" (the turn was paused) or "finalize".
    """
    if state["done"]:
        return "end"
    last = state["last"]
    if last.tool_calls:
        return "tools"
    if last.stop_reason == "pause_turn":
        return "model"
    return "finalize"


def after_finalize(state: RunState) -> str:
    """Where to go after finalize: end, or back to the model for a repair turn.

    Args:
        state: The run state after finalize.

    Returns:
        "end" or "model".
    """
    return "end" if state["done"] else "model"


def to_result(state: RunState, tracer: Tracer, ctx: ToolContext, question: str) -> AgentResult:
    """Close the trace and package the final state as an AgentResult.

    Args:
        state: The final run state.
        tracer: The run's tracer; it is finished here.
        ctx: The tool context, for the tool sequence and the asking day.
        question: The user's question.

    Returns:
        The run's result.
    """
    answer = state["answer"] or {"status": "error", "reason": "no answer"}
    totals = tracer.finish(answer, state["notes"], state["error"], state["ended_by"])
    log.info(
        "run %s end status=%s ended_by=%s model_calls=%s tool_calls=%s wall_ms=%.0f error=%s",
        tracer.run_id,
        answer.get("status"),
        state["ended_by"],
        totals.get("model_calls"),
        totals.get("tool_calls"),
        totals.get("wall_ms", 0),
        state["error"],
    )
    return AgentResult(
        answer=answer,
        guardrail_notes=state["notes"],
        error=state["error"],
        ended_by=state["ended_by"],
        run_id=tracer.run_id,
        trace_path=str(tracer.path) if tracer.path else None,
        totals=totals,
        tool_sequence=list(ctx.calls),
        engine=tracer.engine,
        model=tracer.model,
        as_of=ctx.as_of,
        question=question,
        llm_calls=tracer.llm_calls,
    )
