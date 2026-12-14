"""The utility agent: gather by what each item is worth, not by feel.

One run, as in `docs/problem/04` and `06`:

1. One model call reads the trigger: which needs matter, and how likely.
2. A loop of plain arithmetic: look up candidates, score each, take the
   best one if it is worth its cost, update what is covered, look again.
3. One model call writes the brief from the items taken.

This is the "utility scoring on raw chunks" system of `docs/problem/08`:
candidates are raw messages, because there is no claim store yet.

The loop is deterministic code over ports. It reads no clock, file or
network itself, so the same function runs in process (the command line,
the evals) and inside a Temporal workflow, where each port is an activity.
"""

from typing import Any, Protocol

import pydantic

from utility_driven_rag_agent.gathering.application import gathering_service
from utility_driven_rag_agent.gathering.domain import briefs
from utility_driven_rag_agent.gathering.domain import candidates
from utility_driven_rag_agent.gathering.domain import needs
from utility_driven_rag_agent.gathering.domain import scoring
from utility_driven_rag_agent.gathering.domain import traces

AGENT_NAME = "utility"
READER = "reader"
WRITER = "writer"


class ReadResult(pydantic.BaseModel, frozen=True):
    """The reading call's answer. `reading` is None when it gave none."""

    reading: needs.Reading | None
    step: traces.TraceStep
    detail: str = ""


class WriteItem(pydantic.BaseModel, frozen=True):
    """One taken item, as the writer is shown it."""

    id: str
    date: str
    sender: str
    subject: str
    need: needs.NeedKind | None
    text: str


class WriteRequest(pydantic.BaseModel, frozen=True):
    """Everything the writer gets: the trigger and the items taken."""

    request: gathering_service.RunRequest
    items: list[WriteItem]
    # Needs that likely matter and that no taken item covers.
    uncovered: list[needs.NeedKind]
    # How much of the run's time limit is left for this call.
    seconds_left: float


class WriteResult(pydantic.BaseModel, frozen=True):
    """The writing call's answer. `brief` is None when it gave none."""

    brief: briefs.Brief | None
    step: traces.TraceStep
    detail: str = ""


class SituationReader(Protocol):
    """Port: the model call that reads the trigger. Must not raise."""

    async def read(self, request: gathering_service.RunRequest) -> ReadResult:
        """Says which needs matter for this trigger, and how likely."""
        ...


class Lookups(Protocol):
    """Port: the mailbox, for finding candidates."""

    async def find(
        self,
        request: candidates.LookupRequest,
        context: candidates.LookupContext,
    ) -> candidates.Found:
        """Returns the messages one lookup finds, sent before `as_of`."""
        ...

    async def duplicates(
        self, taken_ids: list[str], candidate_ids: list[str]
    ) -> list[str]:
        """Returns the candidates whose new text a taken item holds."""
        ...


class BriefWriter(Protocol):
    """Port: the model call that writes the brief. Must not raise."""

    async def write(self, ask: WriteRequest) -> WriteResult:
        """Writes the brief from the items taken."""
        ...


class Clock(Protocol):
    """Port: time, in seconds. Only differences are used."""

    def now(self) -> float:
        """Returns the current time."""
        ...


class _Taken(pydantic.BaseModel, frozen=True):
    row: scoring.ScoreRow
    hit: candidates.Hit


class _Gathered(pydantic.BaseModel, frozen=True):
    taken: list[_Taken]
    states: list[needs.NeedState]
    stop: briefs.StopReason
    detail: str


class _Log:
    """The steps and events of one run, reported as they happen."""

    def __init__(
        self, sink: gathering_service.EventSink | None, clock: Clock
    ) -> None:
        self.steps: list[traces.TraceStep] = []
        self.events: list[traces.RunEvent] = []
        self._sink = sink
        self._clock = clock
        self._started = clock.now()

    def elapsed(self) -> float:
        return self._clock.now() - self._started

    def emit(self, kind: traces.EventKind, **fields: Any) -> None:
        event = traces.RunEvent(
            seq=len(self.events),
            at_seconds=round(self.elapsed(), 3),
            agent=AGENT_NAME,
            kind=kind,
            **fields,
        )
        self.events.append(event)
        if self._sink is not None:
            self._sink.emit(event)

    def starting(self, name: str) -> None:
        self.emit(traces.EventKind.STEP_STARTED, name=name)

    def done(self, step: traces.TraceStep) -> None:
        self.steps.append(step)
        self.emit(traces.EventKind.STEP, name=step.name, step=step)


def lookup_text(request: gathering_service.RunRequest) -> str:
    """The trigger as a search query: its subject and new text.

    Quoted text is left out: it is earlier mail, not the trigger.
    """
    message = request.trigger_message
    if message is None:
        return request.trigger
    return f"{message.subject} {message.body}"


def _first_lookups(
    request: gathering_service.RunRequest,
    queries: dict[needs.NeedKind, list[str]],
    config: scoring.ScoringConfig,
) -> list[candidates.LookupRequest]:
    """The lookups a run starts with: by text, then by links."""
    message = request.trigger_message
    source = message.id if message is not None else ""
    plan = [
        candidates.LookupRequest(
            route=candidates.Route.TRIGGER,
            query=lookup_text(request),
            limit=config.text_limit,
        )
    ]
    if request.goal:
        plan.append(
            candidates.LookupRequest(
                route=candidates.Route.GOAL,
                query=request.goal,
                limit=config.text_limit,
            )
        )
    for kind in needs.NeedKind:
        for query in queries[kind]:
            plan.append(
                candidates.LookupRequest(
                    route=candidates.Route.NEED,
                    query=query,
                    need=kind,
                    limit=config.text_limit,
                )
            )
    if message is not None:
        plan.append(
            candidates.LookupRequest(
                route=candidates.Route.THREAD,
                thread_id=message.thread_id,
                source_id=source,
                limit=config.thread_limit,
            )
        )
        figures = candidates.figures_of(message)
    else:
        figures = candidates.figures(request.trigger)
    if figures:
        plan.append(
            candidates.LookupRequest(
                route=candidates.Route.FIGURES,
                figures=figures,
                source_id=source,
                limit=config.figures_limit,
            )
        )
    return plan


def _next_lookups(
    taken: _Taken, config: scoring.ScoringConfig
) -> list[candidates.LookupRequest]:
    """Where an item just taken points: its thread, and its figures."""
    plan = [
        candidates.LookupRequest(
            route=candidates.Route.THREAD,
            thread_id=taken.hit.thread_id,
            source_id=taken.hit.id,
            limit=config.thread_limit,
        )
    ]
    if taken.hit.figures:
        plan.append(
            candidates.LookupRequest(
                route=candidates.Route.FIGURES,
                figures=taken.hit.figures,
                source_id=taken.hit.id,
                limit=config.figures_limit,
            )
        )
    return plan


def _link(
    ask: candidates.LookupRequest,
    taken: list[_Taken],
    config: scoring.ScoringConfig,
) -> dict[needs.NeedKind, float]:
    """The least a message matches because this lookup reached it."""
    if ask.route is candidates.Route.FIGURES:
        return {needs.NeedKind.STATE: config.link_figure}
    if ask.route is not candidates.Route.THREAD:
        return {}
    for item in taken:
        if item.hit.id == ask.source_id:
            # The thread of a taken item links as well as that item matched.
            return {
                kind: config.link_thread * matched
                for kind, matched in item.row.match.items()
            }
    return {kind: config.link_thread for kind in needs.NeedKind}


def _label(ask: candidates.LookupRequest) -> str:
    if ask.need is not None:
        return f"{ask.route.value}:{ask.need.value}"
    return ask.route.value


class _Pool:
    """The candidates of one run, in the order they were first found."""

    def __init__(self, trigger_id: str | None, as_of: str | None) -> None:
        self.candidates: dict[str, scoring.Candidate] = {}
        self._trigger_id = trigger_id
        self._as_of = as_of

    def merge(
        self,
        found: candidates.Found,
        link: dict[needs.NeedKind, float],
    ) -> int:
        """Adds what a lookup found. Returns how many messages are new."""
        label = _label(found.request)
        added = 0
        for hit in found.hits:
            # The trigger is not evidence for itself, and nothing dated
            # as_of or later may be seen, whatever the adapter returned.
            if hit.id == self._trigger_id:
                continue
            if self._as_of is not None and hit.sent_at >= self._as_of:
                continue
            known = self.candidates.get(hit.id)
            if known is None:
                added += 1
                self.candidates[hit.id] = scoring.Candidate(
                    hit=hit, floor=dict(link), routes=[label]
                )
                continue
            floor = dict(known.floor)
            for kind, least in link.items():
                floor[kind] = max(floor.get(kind, 0.0), least)
            routes = known.routes
            if label not in routes:
                routes = [*routes, label]
            self.candidates[hit.id] = scoring.Candidate(
                hit=known.hit, floor=floor, routes=routes
            )
        return added


async def _look(
    ask: candidates.LookupRequest,
    context: candidates.LookupContext,
    lookups: Lookups,
    pool: _Pool,
    taken: list[_Taken],
    config: scoring.ScoringConfig,
    log: _Log,
) -> int | None:
    """Runs one lookup. Returns how many new messages, None if it failed."""
    name = f"lookup:{ask.route.value}"
    arguments = ask.model_dump(mode="json", exclude_defaults=True)
    log.starting(name)
    try:
        found = await lookups.find(ask, context)
    except Exception as problem:  # noqa: BLE001  A failed lookup is skipped.
        detail = f"failed: {type(problem).__name__}: {problem}"
        log.done(
            traces.TraceStep(
                kind=traces.StepKind.TOOL,
                name=name,
                latency_seconds=0.0,
                arguments=arguments,
                result={"error": detail},
                note="failed, the run went on without it",
            )
        )
        log.emit(traces.EventKind.LOOKUP_SKIPPED, lookup=ask, detail=detail)
        return None
    added = pool.merge(found, _link(ask, taken, config))
    log.done(
        traces.TraceStep(
            kind=traces.StepKind.TOOL,
            name=name,
            latency_seconds=found.latency_seconds,
            arguments=arguments,
            result={
                "returned": len(found.hits),
                "added": added,
                "ids": [hit.id for hit in found.hits],
            },
        )
    )
    log.emit(
        traces.EventKind.CANDIDATES_FOUND,
        lookup=ask,
        returned=len(found.hits),
        added=added,
        pool=len(pool.candidates),
    )
    return added


async def _score(
    pool: _Pool,
    taken: list[_Taken],
    states: list[needs.NeedState],
    lookups: Lookups,
    config: scoring.ScoringConfig,
) -> list[scoring.ScoreRow]:
    """Scores every candidate not yet taken, best first."""
    taken_ids = [item.hit.id for item in taken]
    rest = [
        candidate
        for message_id, candidate in pool.candidates.items()
        if message_id not in taken_ids
    ]
    copies: set[str] = set()
    if taken and rest:
        copies = set(
            await lookups.duplicates(
                taken_ids, [candidate.hit.id for candidate in rest]
            )
        )
    threads = {item.hit.thread_id for item in taken}
    rows: list[scoring.ScoreRow] = []
    for candidate in rest:
        overlap = 0.0
        if candidate.hit.id in copies:
            overlap = config.overlap_duplicate
        elif candidate.hit.thread_id in threads:
            overlap = config.overlap_same_thread
        rows.append(scoring.score(candidate, states, overlap, config))
    return scoring.best_first(rows)


async def _gather(
    request: gathering_service.RunRequest,
    context: candidates.LookupContext,
    states: list[needs.NeedState],
    lookups: Lookups,
    config: scoring.ScoringConfig,
    log: _Log,
) -> _Gathered:
    """The loop: look, score, take the best if worth it, look again."""
    pool = _Pool(context.trigger_id, context.as_of)
    taken: list[_Taken] = []
    plan = _first_lookups(request, context.need_queries, config)
    issued: set[str] = set()
    # Lookups in a row, among those that follow a taken item, that added
    # nothing new. The run's first lookups do not count: they overlap by
    # design, and counting them would end link-following before it began.
    dry = 0
    following = False
    tokens = 0.0
    time_limit = config.gather_time_share * request.time_limit_seconds
    finished = briefs.StopReason.FINISHED

    def stop(reason: briefs.StopReason, detail: str) -> _Gathered:
        log.emit(traces.EventKind.GATHERING_STOPPED, detail=detail)
        return _Gathered(taken=taken, states=states, stop=reason, detail=detail)

    while True:
        if scoring.ceiling(states, config) <= 0:
            if not issued:
                return stop(finished, "nothing is needed from earlier mail")
            return stop(
                finished, "what is still uncovered is not worth a lookup"
            )
        if log.elapsed() > time_limit:
            return stop(briefs.StopReason.TIME_LIMIT, "the time limit is near")
        if len(taken) >= config.max_items:
            return stop(
                briefs.StopReason.BUDGET,
                f"the budget of {config.max_items} items is spent",
            )

        for ask in plan:
            if ask.key() in issued:
                log.emit(
                    traces.EventKind.LOOKUP_SKIPPED,
                    lookup=ask,
                    detail="repeated: this lookup already ran",
                )
                continue
            if len(issued) >= config.max_lookups:
                log.emit(
                    traces.EventKind.LOOKUP_SKIPPED,
                    lookup=ask,
                    detail=(
                        f"the budget of {config.max_lookups} lookups is spent"
                    ),
                )
                break
            issued.add(ask.key())
            added = await _look(ask, context, lookups, pool, taken, config, log)
            if added is not None and following:
                dry = 0 if added else dry + 1
        plan = []
        following = True

        rows = await _score(pool, taken, states, lookups, config)
        log.emit(
            traces.EventKind.CANDIDATES_SCORED,
            rows=rows[: config.rows_per_event],
            pool=len(rows),
        )
        if not rows:
            return stop(finished, "no candidate is left")
        best = rows[0]
        if best.score <= 0:
            log.emit(
                traces.EventKind.ITEM_SKIPPED,
                rows=[best],
                detail="the best candidate is not worth its cost",
            )
            return stop(finished, "the best candidate is not worth its cost")
        hit = pool.candidates[best.id].hit
        if tokens + scoring.item_tokens(hit, config) > config.evidence_tokens:
            return stop(
                briefs.StopReason.BUDGET,
                "the writer's evidence budget is spent",
            )

        item = _Taken(row=best, hit=hit)
        taken = [*taken, item]
        tokens += scoring.item_tokens(hit, config)
        states = [
            needs.cover(state, best.evidence[state.kind]) for state in states
        ]
        log.emit(traces.EventKind.ITEM_TAKEN, rows=[best], states=states)
        # Looking again: an item just taken points to new places. Stop
        # following links once they keep adding nothing.
        if dry < config.dry_lookups_to_stop:
            plan = _next_lookups(item, config)


def _write_request(
    request: gathering_service.RunRequest,
    gathered: _Gathered,
    config: scoring.ScoringConfig,
    seconds_left: float,
) -> WriteRequest:
    oldest_first = sorted(gathered.taken, key=lambda item: item.hit.sent_at)
    return WriteRequest(
        request=request,
        items=[
            WriteItem(
                id=item.hit.id,
                date=item.hit.sent_at[:10],
                sender=item.hit.sender,
                subject=item.hit.subject,
                need=item.row.need,
                text=item.hit.view,
            )
            for item in oldest_first
        ],
        uncovered=[
            state.kind
            for state in gathered.states
            if state.likelihood >= config.uncovered_min_likelihood
            and state.coverage < config.uncovered_max_coverage
        ],
        seconds_left=seconds_left,
    )


async def run(
    request: gathering_service.RunRequest,
    *,
    owner: str,
    reader: SituationReader,
    lookups: Lookups,
    writer: BriefWriter,
    clock: Clock,
    config: scoring.ScoringConfig,
    model_name: str,
    sink: gathering_service.EventSink | None = None,
) -> gathering_service.RunOutcome:
    """Runs one trigger with the utility loop.

    Args:
        request: The trigger, the goal, `as_of` and the run's limits.
        owner: The mailbox owner's address.
        reader: The model call that reads the trigger.
        lookups: The mailbox.
        writer: The model call that writes the brief.
        clock: Time, for the time limit and the events.
        config: The frozen scoring numbers.
        model_name: The model's name, for the run facts.
        sink: Where events are reported while the run goes on.

    Returns:
        A brief, why the run stopped, and every step and event. Only the
        ids of taken items count as returned.
    """
    log = _Log(sink, clock)
    message = request.trigger_message

    log.starting(READER)
    read = await reader.read(request)
    log.done(read.step)
    reading = read.reading or needs.fallback()
    trigger_text = lookup_text(request)
    queries = scoring.clean_queries(reading, trigger_text, request.goal, config)
    states = scoring.start(reading, queries, config)
    log.emit(
        traces.EventKind.READING_FINISHED,
        states=states,
        detail=(
            reading.situation
            if read.reading is not None
            else f"fallback, every need assumed: {read.detail}"
        ),
    )

    context = candidates.LookupContext(
        as_of=request.as_of,
        owner=owner,
        trigger_id=message.id if message is not None else None,
        trigger_text=trigger_text,
        goal=request.goal,
        people=candidates.people(message, owner),
        need_queries=queries,
        figure_max_messages=config.figure_max_messages,
    )
    gathered = await _gather(request, context, states, lookups, config, log)

    log.starting(WRITER)
    seconds_left = max(request.time_limit_seconds - log.elapsed(), 1.0)
    written = await writer.write(
        _write_request(request, gathered, config, seconds_left)
    )
    log.done(written.step)
    stop, detail = gathered.stop, gathered.detail
    brief = written.brief
    if brief is None:
        stop = briefs.StopReason.ERROR
        detail = written.detail
        brief = briefs.Brief(
            situation=(
                f"The run stopped before a brief was written "
                f"({stop.value}). {detail}"
            ),
            evidence=[],
            conflicts=[],
            gaps=["No brief was written, so nothing here was checked."],
            uncertain=[],
        )
    return gathering_service.RunOutcome(
        brief=brief,
        stop_reason=stop,
        stop_detail=detail,
        model=model_name,
        steps=log.steps,
        returned_ids=[item.hit.id for item in gathered.taken],
        seconds=round(log.elapsed(), 3),
        events=log.events,
        agent=AGENT_NAME,
        scoring=config.digest(),
    )


class UtilityAgent:
    """The utility loop behind the `GatheringAgent` port.

    Implements `gathering_service.GatheringAgent`.
    """

    def __init__(
        self,
        *,
        owner: str,
        reader: SituationReader,
        lookups: Lookups,
        writer: BriefWriter,
        clock: Clock,
        config: scoring.ScoringConfig,
        model_name: str,
        events: gathering_service.EventSink | None = None,
    ) -> None:
        """Initializes the agent. The arguments are those of `run`."""
        self._owner = owner
        self._reader = reader
        self._lookups = lookups
        self._writer = writer
        self._clock = clock
        self._config = config
        self._model_name = model_name
        self._events = events

    async def gather(
        self, request: gathering_service.RunRequest
    ) -> gathering_service.RunOutcome:
        """Runs one trigger inside the request's limits.

        Never raises for a run that ends early.
        """
        return await run(
            request,
            owner=self._owner,
            reader=self._reader,
            lookups=self._lookups,
            writer=self._writer,
            clock=self._clock,
            config=self._config,
            model_name=self._model_name,
            sink=self._events,
        )
