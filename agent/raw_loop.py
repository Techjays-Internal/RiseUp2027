"""The agent as a plain while loop: no framework.

model -> (tools -> model)* -> finalize, with at most one repair turn.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from pathlib import Path
from typing import Literal

from agent import core
from agent.llm import Model
from agent.store import Store


def run(
    question: str,
    as_of: dt.date,
    model: Model,
    store: Store | None = None,
    echo: bool = False,
    runs_dir: Path | Literal["default"] | None = "default",
    on_event: Callable[[dict], None] | None = None,
) -> core.AgentResult:
    """Answer one question with the plain loop.

    Args:
        question: The user's question.
        as_of: The asking day; tools see only what was known on it.
        model: The model that drives the run.
        store: Where the tools read data; None uses `default_store()`.
        echo: Print a readable trace line per step to stderr.
        runs_dir: Folder for the trace file, None to write no file, or "default" to use
            the tracer's own default folder.
        on_event: Called with each trace event as it happens (live progress).

    Returns:
        The run's answer, guardrail notes, totals and trace details.
    """
    ctx, tracer, state = core.start_run(
        "raw", question, as_of, model, store, echo, runs_dir, on_event
    )

    step = "model"
    while step != "end":
        if step == "model":
            state.update(core.call_model(state, model, tracer))
            step = core.next_step(state)
        elif step == "tools":
            state.update(core.run_tools(state, ctx, tracer))
            step = "model"
        elif step == "finalize":
            state.update(core.finalize(state, tracer))
            step = core.after_finalize(state)
    return core.to_result(state, tracer, ctx, question)
