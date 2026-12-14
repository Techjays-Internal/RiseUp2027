"""The gathering use case and the ports it needs.

One run: resolve the trigger and its `as_of` time, let the agent gather and
write a brief, check the brief's sources, and write the trace.
"""

import datetime
from typing import Protocol
import uuid

import pydantic

from utility_driven_rag_agent.gathering.domain import arms
from utility_driven_rag_agent.gathering.domain import briefs
from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import traces


class RunRequest(pydantic.BaseModel, frozen=True):
    """What the agent is asked to do, and inside which limits."""

    trigger: str
    # The trigger as a message, when the trigger was a message id.
    trigger_message: mail.Message | None
    goal: str | None
    # Tools may only return mail sent before this. None: the whole mailbox.
    as_of: str | None
    max_steps: int = pydantic.Field(ge=1)
    time_limit_seconds: float = pydantic.Field(gt=0)


class RunOutcome(pydantic.BaseModel, frozen=True):
    """What the agent hands back: always a brief, and why it stopped."""

    brief: briefs.Brief
    stop_reason: briefs.StopReason
    stop_detail: str
    model: str
    steps: list[traces.TraceStep]
    returned_ids: list[str]
    seconds: float
    events: list[traces.RunEvent] = pydantic.Field(
        default_factory=list[traces.RunEvent]
    )
    # Which agent produced this. The baseline is the default.
    agent: str = "baseline"
    # The digest of the scoring config, from the utility agent.
    scoring: str | None = None
    # What an arm of the shared pipeline searched, showed and sent.
    pipeline: arms.PipelineRecord | None = None


class PreparedRun(pydantic.BaseModel, frozen=True):
    """A run that has its id, its start time and its request, and no more.

    Preparing and finishing are separate so that a Temporal workflow can
    do each in an activity and gather in between.
    """

    run_id: str
    started_at: str
    request: RunRequest


class GatheringResult(pydantic.BaseModel, frozen=True):
    """One finished run: the checked brief, its trace, and where that is."""

    trace: traces.Trace
    trace_path: str


class MailStore(Protocol):
    """Port: the mailbox, for looking up one message."""

    def find(self, message_id: str) -> mail.Message | None:
        """Returns the message with this id, or None."""
        ...


class GatheringAgent(Protocol):
    """Port: something that gathers evidence and writes a brief."""

    async def gather(self, request: RunRequest) -> RunOutcome:
        """Runs one trigger inside the request's limits.

        It must not raise for a run that ends early. It returns a brief
        that says so, with the stop reason.
        """
        ...


class EventSink(Protocol):
    """Port: somewhere to report a run's events while it is going.

    `emit` may be called from a worker thread, because tools run in one.
    """

    def emit(self, event: traces.RunEvent) -> None:
        """Takes one event. Must not block for long, and must not raise."""
        ...


class TraceSink(Protocol):
    """Port: somewhere to keep the trace of a run."""

    def write(self, trace: traces.Trace) -> str:
        """Stores the trace and returns where it is."""
        ...


class GatheringService:
    """Use cases for gathering."""

    def __init__(
        self,
        store: MailStore,
        agent: GatheringAgent,
        sink: TraceSink,
        *,
        max_steps: int,
        time_limit_seconds: float,
    ) -> None:
        """Initializes the service.

        Args:
            store: The mailbox.
            agent: The adapter that gathers and writes the brief.
            sink: Where traces go.
            max_steps: The most model calls one run may make.
            time_limit_seconds: The most time one run may take.
        """
        self._store = store
        self._agent = agent
        self._sink = sink
        self._max_steps = max_steps
        self._time_limit_seconds = time_limit_seconds

    async def run(
        self,
        trigger: str,
        *,
        goal: str | None = None,
        as_of: str | None = None,
    ) -> GatheringResult:
        """Runs one trigger end to end and writes its trace.

        Args:
            trigger: Free text, or the id of a message in the mailbox.
            goal: What the brief is for, if known.
            as_of: Tools return only mail sent before this time. When the
                trigger is a message and this is None, it is that message's
                time. For free text with None, the whole mailbox is open.

        Returns:
            The brief after the source check, with its trace.
        """
        prepared = self.prepare(trigger, goal=goal, as_of=as_of)
        outcome = await self._agent.gather(prepared.request)
        return self.finish(prepared, outcome)

    def prepare(
        self,
        trigger: str,
        *,
        goal: str | None = None,
        as_of: str | None = None,
    ) -> PreparedRun:
        """Gives a run its id and resolves the trigger and its `as_of`.

        Args:
            trigger: Free text, or the id of a message in the mailbox.
            goal: What the brief is for, if known.
            as_of: See `run`.
        """
        started_at = datetime.datetime.now(datetime.UTC)
        run_id = f"{started_at:%Y%m%dT%H%M%SZ}-{uuid.uuid4().hex[:8]}"
        message = self._store.find(trigger.strip())
        if as_of is None and message is not None:
            as_of = message.sent_at
        return PreparedRun(
            run_id=run_id,
            started_at=started_at.isoformat(timespec="seconds"),
            request=RunRequest(
                trigger=trigger,
                trigger_message=message,
                goal=goal,
                as_of=as_of,
                max_steps=self._max_steps,
                time_limit_seconds=self._time_limit_seconds,
            ),
        )

    def finish(
        self, prepared: PreparedRun, outcome: RunOutcome
    ) -> GatheringResult:
        """Checks the brief's sources, counts the run and writes the trace.

        Args:
            prepared: What `prepare` returned for this run.
            outcome: What the agent handed back for its request.
        """
        request = prepared.request
        message = request.trigger_message
        checked = briefs.check_sources(
            outcome.brief, frozenset(outcome.returned_ids)
        )
        model_steps = [
            step for step in outcome.steps if step.kind is traces.StepKind.MODEL
        ]
        facts = briefs.RunFacts(
            run_id=prepared.run_id,
            agent=outcome.agent,
            model=outcome.model,
            stop_reason=outcome.stop_reason,
            stop_detail=outcome.stop_detail,
            model_calls=len(model_steps),
            tool_calls=len(outcome.steps) - len(model_steps),
            input_tokens=sum(step.input_tokens for step in model_steps),
            output_tokens=sum(step.output_tokens for step in model_steps),
            seconds=outcome.seconds,
            max_steps=request.max_steps,
            time_limit_seconds=request.time_limit_seconds,
            as_of=request.as_of,
            returned_ids=outcome.returned_ids,
            late_ids=self._late(outcome.returned_ids, request.as_of),
            dropped_ids=checked.dropped_ids,
            dropped_items=checked.dropped_items,
            scoring=outcome.scoring,
        )
        trace = traces.Trace(
            run_id=prepared.run_id,
            started_at=prepared.started_at,
            trigger=request.trigger,
            trigger_id=message.id if message is not None else None,
            goal=request.goal,
            steps=outcome.steps,
            brief=checked.brief,
            run=facts,
            events=outcome.events,
            pipeline=outcome.pipeline,
        )
        return GatheringResult(trace=trace, trace_path=self._sink.write(trace))

    def _late(self, returned_ids: list[str], as_of: str | None) -> list[str]:
        """Returned ids dated on or after `as_of`. Looking ahead is a bug."""
        if as_of is None:
            return []
        late: list[str] = []
        for message_id in returned_ids:
            message = self._store.find(message_id)
            if message is not None and message.sent_at >= as_of:
                late.append(message_id)
        return late
