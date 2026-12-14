"""The comparison workflow: the baseline, then the utility agent.

The workflow keeps every event of both runs, in the order they happened,
and answers a query with the events after a cursor. That is how the page
follows a run: it asks again and again.

The utility loop runs here, as workflow code. It is plain arithmetic over
ports, and each port below is an activity. So Temporal shows every model
call and every lookup of the utility agent as a step of its own.

Temporal re-imports this file in a sandbox for every run. Keep it free of
side effects.
"""

import datetime

from temporalio import common
from temporalio import exceptions
from temporalio import workflow

with workflow.unsafe.imports_passed_through():
    from utility_driven_rag_agent.gathering.application import (
        comparison_service,
    )
    from utility_driven_rag_agent.gathering.application import gathering_service
    from utility_driven_rag_agent.gathering.application import utility_loop
    from utility_driven_rag_agent.gathering.domain import candidates
    from utility_driven_rag_agent.gathering.domain import comparisons
    from utility_driven_rag_agent.gathering.domain import scoring
    from utility_driven_rag_agent.gathering.domain import traces
    from utility_driven_rag_agent.gathering.infrastructure.temporal import (
        activities,
    )

_Activities = activities.GatheringActivities

# Mailbox work and bookkeeping: quick, and safe to try again.
_QUICK = datetime.timedelta(seconds=30)
_RETRY = common.RetryPolicy(maximum_attempts=3)
# A model call is not tried again: its time is the run's time.
_ONCE = common.RetryPolicy(maximum_attempts=1)
# On top of a run's own time limit, for a model call to come back.
_GRACE_SECONDS = 30.0
_HEARTBEAT = datetime.timedelta(seconds=30)


def _within(seconds: float) -> datetime.timedelta:
    return datetime.timedelta(seconds=seconds + _GRACE_SECONDS)


def _failed_step(name: str, problem: Exception) -> traces.TraceStep:
    return traces.TraceStep(
        kind=traces.StepKind.MODEL,
        name=name,
        latency_seconds=0.0,
        result={"error": f"{type(problem).__name__}: {problem}"},
        note="the activity failed",
    )


class _Reader:
    """`utility_loop.SituationReader` as an activity."""

    async def read(
        self, request: gathering_service.RunRequest
    ) -> utility_loop.ReadResult:
        try:
            return await workflow.execute_activity_method(
                _Activities.read_situation,
                request,
                start_to_close_timeout=_within(request.time_limit_seconds),
                retry_policy=_ONCE,
            )
        except exceptions.ActivityError as problem:
            return utility_loop.ReadResult(
                reading=None,
                step=_failed_step(utility_loop.READER, problem),
                detail=str(problem),
            )


class _Lookups:
    """`utility_loop.Lookups` as activities."""

    async def find(
        self,
        request: candidates.LookupRequest,
        context: candidates.LookupContext,
    ) -> candidates.Found:
        return await workflow.execute_activity_method(
            _Activities.find_candidates,
            activities.FindRequest(request=request, context=context),
            start_to_close_timeout=_QUICK,
            retry_policy=_RETRY,
        )

    async def duplicates(
        self, taken_ids: list[str], candidate_ids: list[str]
    ) -> list[str]:
        return await workflow.execute_activity_method(
            _Activities.find_duplicates,
            activities.DuplicatesRequest(
                taken_ids=taken_ids, candidate_ids=candidate_ids
            ),
            start_to_close_timeout=_QUICK,
            retry_policy=_RETRY,
        )


class _Writer:
    """`utility_loop.BriefWriter` as an activity."""

    async def write(
        self, ask: utility_loop.WriteRequest
    ) -> utility_loop.WriteResult:
        try:
            return await workflow.execute_activity_method(
                _Activities.write_brief,
                ask,
                start_to_close_timeout=_within(ask.seconds_left),
                retry_policy=_ONCE,
            )
        except exceptions.ActivityError as problem:
            return utility_loop.WriteResult(
                brief=None,
                step=_failed_step(utility_loop.WRITER, problem),
                detail=str(problem),
            )


class _Clock:
    """`utility_loop.Clock` on the workflow's own time.

    A workflow may not read the real clock. Its time moves on whenever an
    activity comes back, which is all the loop needs.
    """

    def now(self) -> float:
        return workflow.time()


@workflow.defn
class ComparisonWorkflow:
    """Runs both agents on one trigger and compares what they found."""

    def __init__(self) -> None:
        """Starts with nothing known and no events."""
        self._phase = comparisons.Phase.PREPARING
        self._setup: comparison_service.Setup | None = None
        self._events: list[traces.RunEvent] = []
        self._seen: set[tuple[str, int]] = set()
        self._baseline: comparisons.AgentResult | None = None
        self._utility: comparisons.AgentResult | None = None
        self._proof: comparisons.Proof | None = None

    def emit(self, event: traces.RunEvent) -> None:
        """Keeps one event. Also the utility loop's event sink."""
        key = (event.agent, event.seq)
        if key not in self._seen:
            self._seen.add(key)
            self._events.append(event)

    @workflow.signal(name=activities.EVENTS_SIGNAL)
    def report_events(self, events: list[traces.RunEvent]) -> None:
        """Takes the baseline's events while its activity runs."""
        for event in events:
            self.emit(event)

    @workflow.query
    def progress(self, cursor: int) -> comparison_service.Progress:
        """Where the comparison is, and the events from `cursor` on."""
        setup = self._setup
        return comparison_service.Progress(
            phase=self._phase,
            case_id=(
                setup.case.case_id
                if setup is not None and setup.case is not None
                else None
            ),
            request=setup.baseline.request if setup is not None else None,
            owner=setup.owner if setup is not None else "",
            model=setup.model if setup is not None else "",
            context_tokens=setup.context_tokens if setup is not None else 0,
            events=self._events[cursor:],
            next_cursor=len(self._events),
            baseline=self._baseline,
            utility=self._utility,
            proof=self._proof,
        )

    @workflow.run
    async def run(
        self, request: comparisons.ComparisonRequest
    ) -> comparison_service.Progress:
        """Runs the comparison and returns its final state, without events."""
        setup = await workflow.execute_activity_method(
            _Activities.prepare,
            request,
            start_to_close_timeout=_QUICK,
            retry_policy=_RETRY,
        )
        self._setup = setup
        run = setup.baseline.request

        self._phase = comparisons.Phase.BASELINE
        outcome = await workflow.execute_activity_method(
            _Activities.run_baseline,
            run,
            start_to_close_timeout=_within(run.time_limit_seconds),
            heartbeat_timeout=_HEARTBEAT,
            retry_policy=_ONCE,
        )
        # Whatever a failed signal lost is in the outcome.
        for event in outcome.events:
            self.emit(event)
        self._baseline = await self._finish(setup.baseline, outcome, setup)

        self._phase = comparisons.Phase.UTILITY
        outcome = await utility_loop.run(
            run,
            owner=setup.owner,
            reader=_Reader(),
            lookups=_Lookups(),
            writer=_Writer(),
            clock=_Clock(),
            config=scoring.ScoringConfig(),
            model_name=setup.model,
            sink=self,
        )
        self._utility = await self._finish(setup.utility, outcome, setup)

        self._phase = comparisons.Phase.COMPARING
        self._proof = await workflow.execute_activity_method(
            _Activities.compare,
            activities.CompareRequest(
                request=run,
                case=setup.case,
                baseline=self._baseline,
                utility=self._utility,
            ),
            start_to_close_timeout=datetime.timedelta(seconds=60),
            retry_policy=_RETRY,
        )
        self._phase = comparisons.Phase.DONE
        return self.progress(len(self._events))

    async def _finish(
        self,
        prepared: gathering_service.PreparedRun,
        outcome: gathering_service.RunOutcome,
        setup: comparison_service.Setup,
    ) -> comparisons.AgentResult:
        return await workflow.execute_activity_method(
            _Activities.finish_run,
            activities.FinishRequest(
                prepared=prepared, outcome=outcome, case=setup.case
            ),
            start_to_close_timeout=_QUICK,
            retry_policy=_RETRY,
        )
