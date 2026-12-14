"""Activities: the steps of a comparison that touch the outside world.

The baseline runs as ONE activity, because its loop belongs to Pydantic AI
and is kept as it is. While it runs, it signals its steps to the workflow,
so the page sees them as they happen. The utility agent's loop is workflow
code, and each of its model calls and lookups is an activity of its own.
"""

import asyncio
from collections.abc import Callable, Sequence

import pydantic
from temporalio import activity
from temporalio import exceptions

from utility_driven_rag_agent.gathering.application import comparison_service
from utility_driven_rag_agent.gathering.application import gathering_service
from utility_driven_rag_agent.gathering.application import utility_loop
from utility_driven_rag_agent.gathering.domain import candidates
from utility_driven_rag_agent.gathering.domain import comparisons
from utility_driven_rag_agent.gathering.domain import grading
from utility_driven_rag_agent.gathering.domain import traces
from utility_driven_rag_agent.gathering.infrastructure import reference_search
from utility_driven_rag_agent.shared import errors

# The signal that carries the baseline's events into the workflow.
EVENTS_SIGNAL = "report_events"

# While the baseline runs, the worker says it is alive at least this often.
HEARTBEAT_SECONDS = 5.0


class FindRequest(pydantic.BaseModel, frozen=True):
    """One lookup with the facts of its run."""

    request: candidates.LookupRequest
    context: candidates.LookupContext


class DuplicatesRequest(pydantic.BaseModel, frozen=True):
    """Which of the candidates repeat a taken item?"""

    taken_ids: list[str]
    candidate_ids: list[str]


class FinishRequest(pydantic.BaseModel, frozen=True):
    """A run to check, count, grade and write down."""

    prepared: gathering_service.PreparedRun
    outcome: gathering_service.RunOutcome
    case: grading.Case | None


class CompareRequest(pydantic.BaseModel, frozen=True):
    """Two finished runs of one request."""

    request: gathering_service.RunRequest
    case: grading.Case | None
    baseline: comparisons.AgentResult
    utility: comparisons.AgentResult


BaselineFactory = Callable[
    [gathering_service.EventSink], gathering_service.GatheringAgent
]


class _Relay:
    """Passes events from the agent to the task that signals them.

    Implements `gathering_service.EventSink`. `emit` may be called from a
    worker thread, so it only hands the event to the event loop.
    """

    def __init__(self) -> None:
        self._loop = asyncio.get_running_loop()
        self.queue: asyncio.Queue[traces.RunEvent | None] = asyncio.Queue()

    def emit(self, event: traces.RunEvent) -> None:
        self._loop.call_soon_threadsafe(self.queue.put_nowait, event)

    def close(self) -> None:
        """Ends the stream, after every event emitted so far."""
        self._loop.call_soon_threadsafe(self.queue.put_nowait, None)


async def _signal_events(relay: _Relay) -> None:
    """Signals events to the workflow in batches until the relay closes.

    A signal that fails is dropped. The workflow adds what it missed from
    the run's outcome, so the page may see those events late, never wrong.
    """
    info = activity.info()
    if info.workflow_id is None:
        raise RuntimeError("The baseline activity runs only in a workflow.")
    handle = activity.client().get_workflow_handle(
        info.workflow_id, run_id=info.workflow_run_id
    )
    open_ = True
    while open_:
        try:
            first = await asyncio.wait_for(relay.queue.get(), HEARTBEAT_SECONDS)
        except TimeoutError:
            activity.heartbeat()
            continue
        batch: list[traces.RunEvent] = []
        waiting: list[traces.RunEvent | None] = [first]
        while not relay.queue.empty():
            waiting.append(relay.queue.get_nowait())
        for event in waiting:
            if event is None:
                open_ = False
            else:
                batch.append(event)
        if batch:
            try:
                await handle.signal(EVENTS_SIGNAL, batch)
            except Exception:  # noqa: BLE001  The outcome has every event.
                activity.logger.warning(
                    "Could not signal %d events.", len(batch)
                )
        activity.heartbeat()


class GatheringActivities:
    """The activities of a comparison, with what they need to work.

    `worker.py` builds this once with the real adapters.
    """

    def __init__(
        self,
        *,
        service: gathering_service.GatheringService,
        build_baseline: BaselineFactory,
        reader: utility_loop.SituationReader,
        lookups: utility_loop.Lookups,
        writer: utility_loop.BriefWriter,
        search: reference_search.ReferenceSearch,
        store: gathering_service.MailStore,
        cases: Sequence[grading.Case],
        owner: str,
        model: str,
        context_tokens: int,
        embed_model: str,
    ) -> None:
        """Initializes the activities.

        Args:
            service: Prepares and finishes runs. Its own agent is not used.
            build_baseline: Builds the baseline agent around an event sink.
            reader: The utility agent's reading call.
            lookups: The mailbox, for the utility agent.
            writer: The utility agent's writing call.
            search: The plain-search ranks the agents are held against.
            store: The mailbox, for the headers of the proof table.
            cases: The golden set.
            owner: The mailbox owner's address.
            model: The model's name, for the run facts.
            context_tokens: How many tokens the model reads at most.
            embed_model: The embedding model's name, for the proof table.
        """
        self._service = service
        self._build_baseline = build_baseline
        self._reader = reader
        self._lookups = lookups
        self._writer = writer
        self._search = search
        self._store = store
        self._cases = cases
        self._owner = owner
        self._model = model
        self._context_tokens = context_tokens
        self._embed_model = embed_model

    @activity.defn
    async def prepare(
        self, request: comparisons.ComparisonRequest
    ) -> comparison_service.Setup:
        """Resolves the trigger and gives each of the two runs its id."""
        try:
            filled, case = comparison_service.resolve(request, self._cases)
        except errors.NotFoundError as problem:
            raise exceptions.ApplicationError(
                str(problem), non_retryable=True
            ) from problem
        baseline = self._service.prepare(
            filled.trigger, goal=filled.goal, as_of=filled.as_of
        )
        utility = self._service.prepare(
            filled.trigger, goal=filled.goal, as_of=filled.as_of
        )
        return comparison_service.Setup(
            baseline=baseline,
            utility=utility,
            case=case,
            owner=self._owner,
            model=self._model,
            context_tokens=self._context_tokens,
        )

    @activity.defn
    async def run_baseline(
        self, request: gathering_service.RunRequest
    ) -> gathering_service.RunOutcome:
        """Runs the baseline agent, signalling each step as it happens."""
        relay = _Relay()
        signalling = asyncio.create_task(_signal_events(relay))
        try:
            return await self._build_baseline(relay).gather(request)
        finally:
            relay.close()
            await signalling

    @activity.defn
    async def read_situation(
        self, request: gathering_service.RunRequest
    ) -> utility_loop.ReadResult:
        """The utility agent's first model call: which needs matter."""
        return await self._reader.read(request)

    @activity.defn
    async def find_candidates(self, ask: FindRequest) -> candidates.Found:
        """One lookup of the utility agent in the mailbox."""
        return await self._lookups.find(ask.request, ask.context)

    @activity.defn
    async def find_duplicates(self, ask: DuplicatesRequest) -> list[str]:
        """The candidates whose new text a taken item already holds."""
        return await self._lookups.duplicates(ask.taken_ids, ask.candidate_ids)

    @activity.defn
    async def write_brief(
        self, ask: utility_loop.WriteRequest
    ) -> utility_loop.WriteResult:
        """The utility agent's second model call: the brief."""
        return await self._writer.write(ask)

    @activity.defn
    async def finish_run(self, ask: FinishRequest) -> comparisons.AgentResult:
        """Checks the brief's sources, writes the trace, grades the run."""
        result = self._service.finish(ask.prepared, ask.outcome)
        trace = result.trace
        return comparisons.AgentResult(
            agent=trace.run.agent,
            run=trace.run,
            brief=trace.brief,
            trace_path=result.trace_path,
            grade=(
                grading.grade(ask.case, trace) if ask.case is not None else None
            ),
        )

    @activity.defn
    async def compare(self, ask: CompareRequest) -> comparisons.Proof:
        """Ranks what matters by plain search, for the proof table."""
        wanted = comparisons.proof_ids(ask.case, ask.baseline, ask.utility)
        messages = [
            message
            for message in map(self._store.find, wanted)
            if message is not None
        ]
        ranks = await self._search.ranks(
            ask.request, [message.id for message in messages]
        )
        return comparisons.Proof(
            rows=comparisons.proof_rows(
                messages, ranks, ask.case, ask.baseline, ask.utility
            ),
            semantic_model=(
                self._embed_model if self._search.semantic else None
            ),
        )
