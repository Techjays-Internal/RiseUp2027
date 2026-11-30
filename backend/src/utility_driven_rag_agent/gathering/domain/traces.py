"""The step trace of one run: what was called, what came back, what it cost.

The brief is for the person who has to act. The trace is for the developer
and the evaluator: it answers "why did the run do what it did?".
"""

import enum
from typing import Any

import pydantic

from utility_driven_rag_agent.gathering.domain import briefs


class StepKind(enum.StrEnum):
    """What a step was."""

    MODEL = "model"
    TOOL = "tool"


class TraceStep(pydantic.BaseModel, frozen=True):
    """One model call or one tool call.

    For a model call, `name` is the agent that made it (gatherer or writer)
    and `result` holds the reply: its text and the tool calls it asked for.
    For a tool call, `name` is the tool, and `result` is what went back to
    the model.
    """

    kind: StepKind
    name: str
    latency_seconds: float
    input_tokens: int = 0
    output_tokens: int = 0
    arguments: dict[str, Any] = pydantic.Field(default_factory=dict[str, Any])
    result: dict[str, Any] = pydantic.Field(default_factory=dict[str, Any])
    note: str = ""


class Trace(pydantic.BaseModel, frozen=True):
    """Everything about one run, as written to `runs/<run_id>/trace.json`."""

    run_id: str
    started_at: str
    trigger: str
    trigger_id: str | None
    goal: str | None
    steps: list[TraceStep]
    brief: briefs.Brief
    run: briefs.RunFacts
