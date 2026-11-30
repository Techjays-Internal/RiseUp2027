"""The three steps of one agent run, shared by the raw loop and the LangGraph graph.

Each step takes the run state and returns the keys it changes, so the raw loop can apply
them with dict.update and LangGraph can use them as nodes unchanged.
"""

from __future__ import annotations

import datetime as dt
import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, TypedDict

from agent.llm import Model, ModelError
from agent.output import AnswerError, apply_guardrails, extract_json, validate
from agent.prompts import REPAIR_MESSAGE, system_prompt
from agent.store import Store, default_store
from agent.tools import TOOL_SCHEMAS, ToolContext, run_tool
from agent.trace import Tracer

log = logging.getLogger(__name__)

MAX_TURNS = 6
MAX_REPAIRS = 1


class RunState(TypedDict, total=False):
    """Everything one run carries from step to step.

    Attributes:
        question: The user's question.
        system: The system prompt, with the asking day filled in.
        messages: The conversation so far, in the Anthropic message shape.
        turn: How many model calls have been made.
        last: The ModelTurn of the latest model call.
        forecast: The successful get_forecast result, used by the guardrails.
        repairs: How many repair turns have been used.
        answer: The final answer, once there is one.
        notes: What the guardrails changed in the answer.
        error: Why the run stopped early, if it did.
        done: True once the run should end.
    """

    question: str
    system: str
    messages: list[dict]
    turn: int
    last: Any  # ModelTurn of the latest model call
    forecast: dict | None  # the successful get_forecast result, used by the guardrails
    repairs: int
    answer: dict | None
    notes: list[str]
    error: str | None
    done: bool


@dataclass
class AgentResult:
    """The outcome of one run, as both engines return it.

    Attributes:
        answer: The final answer (an error answer when the run failed).
        guardrail_notes: What the guardrails changed in the answer.
        error: Why the run stopped early, or None.
        run_id: The trace's run id.
        trace_path: Path of the trace file, or None when no file was written.
        totals: Call counts, tokens, cost and timings from the tracer.
        tool_sequence: Names of the tools called, in order.
        engine: "raw" or "graph".
        model: Name of the model that was used.
        as_of: The asking day.
        question: The user's question.
    """

    answer: dict
    guardrail_notes: list[str]
    error: str | None
    run_id: str
    trace_path: str | None
    totals: dict
    tool_sequence: list[str]
    engine: str
    model: str
    as_of: dt.date
    question: str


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
        forecast=None,
        repairs=0,
        answer=None,
        notes=[],
        error=None,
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


def _stop(error: str) -> dict[str, Any]:
    """State update that ends the run with an error answer."""
    return {"done": True, "error": error, "answer": {"status": "error", "reason": error}}


def call_model(state: RunState, model: Model, tracer: Tracer) -> dict[str, Any]:
    """Ask the model for its next turn and add the reply to the conversation.

    Ends the run when the turn limit is reached, the model call fails, the model refuses
    or it runs out of output tokens.

    Args:
        state: The current run state.
        model: The model to call.
        tracer: Records the call.

    Returns:
        The state keys this step changes.
    """
    turn = state["turn"] + 1
    if turn > MAX_TURNS:
        log.warning("stopped after %d model turns without an answer", MAX_TURNS)
        return {"turn": turn, **_stop(f"stopped after {MAX_TURNS} model turns without an answer")}
    try:
        mt = model.respond(state["system"], state["messages"], TOOL_SCHEMAS)
    except ModelError as exc:
        tracer.emit("model_error", turn=turn, error=str(exc))
        log.error("model call failed on turn %d: %s", turn, exc)
        return {"turn": turn, **_stop(str(exc))}
    tracer.model_call(turn, mt)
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
        update.update(
            done=True, answer={"status": "refused", "reason": "the model declined to answer"}
        )
    elif mt.stop_reason == "max_tokens":
        log.warning("the model ran out of output tokens on turn %d", turn)
        update.update(_stop("the model ran out of output tokens"))
    return update


def run_tools(state: RunState, ctx: ToolContext, tracer: Tracer) -> dict[str, Any]:
    """Run every tool call of the latest model turn and send back the results.

    Args:
        state: The current run state; its `last` turn holds the tool calls.
        ctx: The tool context (store and asking day).
        tracer: Records each call.

    Returns:
        The state keys this step changes: the messages with the tool results appended,
        and the get_forecast result when one succeeded.
    """
    results, forecast = [], state["forecast"]
    for call in state["last"].tool_calls:
        result, is_error, latency = run_tool(ctx, call["name"], call["input"])
        tracer.tool_call(call["name"], call["input"], result, is_error, latency)
        if call["name"] == "get_forecast" and not is_error:
            forecast = result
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
        "forecast": forecast,
    }


def finalize(state: RunState, tracer: Tracer) -> dict[str, Any]:
    """Parse and check the model's answer, then apply the guardrails.

    An unusable answer gets one repair turn; after that the run stops with an error.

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
            return _stop(f"no usable answer after a repair turn: {exc}")
        tracer.emit("repair", problem=str(exc))
        log.warning("answer unusable, asking for a repair: %s", exc)
        repair = {"role": "user", "content": REPAIR_MESSAGE.format(problem=exc)}
        return {"repairs": state["repairs"] + 1, "messages": state["messages"] + [repair]}
    answer, notes = apply_guardrails(answer, state["forecast"])
    for note in notes:
        tracer.emit("guardrail", note=note)
        log.info("guardrail: %s", note)
    return {"done": True, "answer": answer, "notes": notes}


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
    totals = tracer.finish(answer, state["notes"], state["error"])
    log.info(
        "run %s end status=%s model_calls=%s tool_calls=%s wall_ms=%.0f error=%s",
        tracer.run_id,
        answer.get("status"),
        totals.get("model_calls"),
        totals.get("tool_calls"),
        totals.get("wall_ms", 0),
        state["error"],
    )
    return AgentResult(
        answer=answer,
        guardrail_notes=state["notes"],
        error=state["error"],
        run_id=tracer.run_id,
        trace_path=str(tracer.path) if tracer.path else None,
        totals=totals,
        tool_sequence=list(ctx.calls),
        engine=tracer.engine,
        model=tracer.model,
        as_of=ctx.as_of,
        question=question,
    )
