"""The step trace of one run: what was called, what came back, what it cost.

The brief is for the person who has to act. The trace is for the developer
and the evaluator: it answers "why did the run do what it did?".
"""

import enum
from typing import Any

import pydantic

from utility_driven_rag_agent.gathering.domain import arms
from utility_driven_rag_agent.gathering.domain import briefs
from utility_driven_rag_agent.gathering.domain import candidates
from utility_driven_rag_agent.gathering.domain import needs
from utility_driven_rag_agent.gathering.domain import scoring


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


class EventKind(enum.StrEnum):
    """What a run event reports."""

    # Both agents.
    STEP_STARTED = "step_started"
    STEP = "step"
    # The utility agent only: what it knows and decides between its calls.
    READING_FINISHED = "reading_finished"
    CANDIDATES_FOUND = "candidates_found"
    LOOKUP_SKIPPED = "lookup_skipped"
    CANDIDATES_SCORED = "candidates_scored"
    ITEM_TAKEN = "item_taken"
    ITEM_SKIPPED = "item_skipped"
    GATHERING_STOPPED = "gathering_stopped"


class RunEvent(pydantic.BaseModel, frozen=True):
    """One thing that happened in a run, reported while the run goes on.

    A trace step is known only when the call has returned. Events also say
    when a call starts, so a viewer can show it as running. `seq` counts
    from zero within one agent's run. `at_seconds` is the time since that
    run started.

    The utility agent's events are its working memory, made visible:

    | Kind | Carries |
    |---|---|
    | reading_finished | the needs in `states`, as the run starts |
    | candidates_found | `lookup`, how many it `returned` and `added` |
    | lookup_skipped | `lookup`, and why in `detail` |
    | candidates_scored | the best `rows`, and the `pool` size |
    | item_taken | its row in `rows`, and `states` after taking it |
    | item_skipped | the best row in `rows`, and why in `detail` |
    | gathering_stopped | why in `detail` |
    """

    seq: int
    at_seconds: float
    agent: str
    kind: EventKind
    # The step this is about: a model call's name, or a tool's.
    name: str = ""
    # The finished step, for a `step` event.
    step: TraceStep | None = None
    # Named `states` because `needs` is the module the type comes from.
    states: list[needs.NeedState] = pydantic.Field(
        default_factory=list[needs.NeedState]
    )
    lookup: candidates.LookupRequest | None = None
    returned: int = 0
    added: int = 0
    rows: list[scoring.ScoreRow] = pydantic.Field(
        default_factory=list[scoring.ScoreRow]
    )
    pool: int = 0
    detail: str = ""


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
    # Empty in traces written before events existed.
    events: list[RunEvent] = pydantic.Field(default_factory=list[RunEvent])
    # Set for a run of an arm of the shared pipeline: what it searched,
    # what it showed the writer, and the writer's exact input.
    pipeline: arms.PipelineRecord | None = None
