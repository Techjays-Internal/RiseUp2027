"""The utility loop on hand-written fakes: no model and no mailbox."""

from utility_driven_rag_agent.gathering.application import gathering_service
from utility_driven_rag_agent.gathering.application import utility_loop
from utility_driven_rag_agent.gathering.domain import briefs
from utility_driven_rag_agent.gathering.domain import candidates
from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import needs
from utility_driven_rag_agent.gathering.domain import scoring
from utility_driven_rag_agent.gathering.domain import traces

OWNER = "owner@example.com"
CONFIG = scoring.ScoringConfig()
COMMITMENTS = needs.NeedKind.COMMITMENTS
STATE = needs.NeedKind.STATE
AS_OF = "2002-06-01T00:00:00Z"

TRIGGER = mail.Message(
    id="m-trigger",
    thread_id="t-trigger",
    sent_at=AS_OF,
    sender="client@example.com",
    to=(OWNER,),
    cc=(),
    subject="Capacity release",
    body="We intend to release the capacity on July 1.",
    quoted="",
)


def _reading(**levels: tuple[needs.Level, list[str]]) -> needs.Reading:
    nothing = needs.NeedReading(likelihood=needs.Level.NONE, queries=[])
    fields = {kind.value: nothing for kind in needs.NeedKind}
    for name, (level, queries) in levels.items():
        fields[name] = needs.NeedReading(likelihood=level, queries=queries)
    return needs.Reading(situation="A release is announced.", **fields)


def _hit(
    message_id: str,
    *,
    share: float = 1.0,
    thread_id: str | None = None,
    sent_at: str = "2002-03-01T00:00:00Z",
    figures: list[str] | None = None,
) -> candidates.Hit:
    return candidates.Hit(
        id=message_id,
        thread_id=thread_id or f"t-{message_id}",
        sent_at=sent_at,
        sender=OWNER,
        subject=f"Subject of {message_id}",
        view=f"Text of {message_id}. " * 5,
        share={kind: share for kind in needs.NeedKind},
        cue={
            kind: candidates.Cue.NEW
            for kind in (COMMITMENTS, needs.NeedKind.REQUESTS, STATE)
        },
        shares_person=True,
        owner_involved=True,
        recipients=1,
        new_chars=100,
        figures=figures or [],
    )


class FakeReader:
    def __init__(self, reading: needs.Reading | None) -> None:
        self._reading = reading

    async def read(
        self, request: gathering_service.RunRequest
    ) -> utility_loop.ReadResult:
        return utility_loop.ReadResult(
            reading=self._reading,
            step=traces.TraceStep(
                kind=traces.StepKind.MODEL,
                name=utility_loop.READER,
                latency_seconds=0.5,
                input_tokens=100,
                output_tokens=20,
            ),
            detail="" if self._reading else "the model gave no reading",
        )


class FakeLookups:
    """Returns prepared hits per route, and counts what it was asked."""

    def __init__(
        self,
        by_route: dict[candidates.Route, list[candidates.Hit]] | None = None,
        *,
        copies: list[str] | None = None,
        failing: candidates.Route | None = None,
    ) -> None:
        self._by_route = by_route or {}
        self._copies = copies or []
        self._failing = failing
        self.asked: list[candidates.LookupRequest] = []
        self.contexts: list[candidates.LookupContext] = []

    async def find(
        self,
        request: candidates.LookupRequest,
        context: candidates.LookupContext,
    ) -> candidates.Found:
        self.asked.append(request)
        self.contexts.append(context)
        if request.route is self._failing:
            raise RuntimeError("mailbox is down")
        return candidates.Found(
            request=request,
            hits=self._by_route.get(request.route, []),
            latency_seconds=0.01,
        )

    async def duplicates(
        self, taken_ids: list[str], candidate_ids: list[str]
    ) -> list[str]:
        return [i for i in candidate_ids if i in self._copies]


class FakeWriter:
    def __init__(self, *, fails: bool = False) -> None:
        self._fails = fails
        self.asks: list[utility_loop.WriteRequest] = []

    async def write(
        self, ask: utility_loop.WriteRequest
    ) -> utility_loop.WriteResult:
        self.asks.append(ask)
        brief = briefs.Brief(
            situation="A release is announced.",
            evidence=[
                briefs.EvidenceItem(
                    claim=item.text,
                    why_it_matters="It bears on the release.",
                    label=briefs.Label.STATED,
                    status=briefs.Status.ACTIVE,
                    message_ids=[item.id],
                )
                for item in ask.items
            ],
            conflicts=[],
            gaps=[kind.value for kind in ask.uncovered],
            uncertain=[],
        )
        return utility_loop.WriteResult(
            brief=None if self._fails else brief,
            step=traces.TraceStep(
                kind=traces.StepKind.MODEL,
                name=utility_loop.WRITER,
                latency_seconds=0.7,
                input_tokens=300,
                output_tokens=40,
            ),
            detail="the model gave no brief" if self._fails else "",
        )


class FakeClock:
    """Moves forward by a fixed amount each time it is read."""

    def __init__(self, tick: float = 0.001) -> None:
        self._now = 0.0
        self._tick = tick

    def now(self) -> float:
        self._now += self._tick
        return self._now


def _request(time_limit_seconds: float = 120.0) -> gathering_service.RunRequest:
    return gathering_service.RunRequest(
        trigger=TRIGGER.id,
        trigger_message=TRIGGER,
        goal="What must be known first?",
        as_of=AS_OF,
        max_steps=8,
        time_limit_seconds=time_limit_seconds,
    )


async def _run(
    reading: needs.Reading | None,
    lookups: FakeLookups,
    *,
    writer: FakeWriter | None = None,
    clock: FakeClock | None = None,
    config: scoring.ScoringConfig = CONFIG,
    time_limit_seconds: float = 120.0,
) -> gathering_service.RunOutcome:
    return await utility_loop.run(
        _request(time_limit_seconds),
        owner=OWNER,
        reader=FakeReader(reading),
        lookups=lookups,
        writer=writer or FakeWriter(),
        clock=clock or FakeClock(),
        config=config,
        model_name="fake",
    )


def _kinds(outcome: gathering_service.RunOutcome) -> list[traces.EventKind]:
    return [event.kind for event in outcome.events]


def _tool_steps(outcome: gathering_service.RunOutcome) -> list[str]:
    return [
        step.name for step in outcome.steps if step.kind is traces.StepKind.TOOL
    ]


HIGH_COMMITMENTS = _reading(commitments=(needs.Level.HIGH, []))


async def test_when_nothing_is_needed_the_mailbox_is_never_asked():
    lookups = FakeLookups({candidates.Route.TRIGGER: [_hit("m-a")]})

    outcome = await _run(_reading(), lookups)

    assert lookups.asked == []
    assert [step.name for step in outcome.steps] == ["reader", "writer"]
    assert outcome.returned_ids == []
    assert outcome.stop_reason is briefs.StopReason.FINISHED
    assert outcome.stop_detail == "nothing is needed from earlier mail"


async def test_every_lookup_is_one_tool_step_and_nothing_else_is():
    lookups = FakeLookups({candidates.Route.TRIGGER: [_hit("m-a")]})

    outcome = await _run(HIGH_COMMITMENTS, lookups)

    assert len(_tool_steps(outcome)) == len(lookups.asked)
    assert _tool_steps(outcome)[:3] == [
        "lookup:trigger",
        "lookup:goal",
        "lookup:thread",
    ]


async def test_the_best_candidate_is_taken_and_coverage_rises():
    lookups = FakeLookups({candidates.Route.TRIGGER: [_hit("m-a")]})

    outcome = await _run(HIGH_COMMITMENTS, lookups)

    taken = [e for e in outcome.events if e.kind is traces.EventKind.ITEM_TAKEN]
    assert [event.rows[0].id for event in taken] == ["m-a"]
    covered = {state.kind: state.coverage for state in taken[0].states}
    assert covered[COMMITMENTS] == 0.5
    assert outcome.returned_ids == ["m-a"]
    assert outcome.agent == "utility"
    assert outcome.scoring == CONFIG.digest()


async def test_a_candidate_matching_too_little_is_skipped_and_the_run_stops():
    lookups = FakeLookups({candidates.Route.TRIGGER: [_hit("m-a", share=0.5)]})

    outcome = await _run(HIGH_COMMITMENTS, lookups)

    assert outcome.returned_ids == []
    assert traces.EventKind.ITEM_SKIPPED in _kinds(outcome)
    assert outcome.stop_detail == "the best candidate is not worth its cost"


async def test_the_trigger_and_mail_dated_as_of_or_later_stay_out_of_pool():
    lookups = FakeLookups(
        {
            candidates.Route.TRIGGER: [
                _hit("m-trigger", sent_at=AS_OF),
                _hit("m-late", sent_at="2002-07-01T00:00:00Z"),
                _hit("m-same", sent_at=AS_OF),
            ]
        }
    )

    outcome = await _run(HIGH_COMMITMENTS, lookups)

    assert outcome.returned_ids == []
    assert outcome.stop_detail == "no candidate is left"


async def test_a_taken_item_sends_the_loop_to_its_thread_and_its_figures():
    lookups = FakeLookups(
        {
            candidates.Route.TRIGGER: [
                _hit("m-a", thread_id="t-old", figures=["35465"])
            ]
        }
    )

    await _run(HIGH_COMMITMENTS, lookups)

    followed = [ask for ask in lookups.asked if ask.source_id == "m-a"]
    assert [(ask.route, ask.thread_id, ask.figures) for ask in followed] == [
        (candidates.Route.THREAD, "t-old", []),
        (candidates.Route.FIGURES, "", ["35465"]),
    ]


async def test_a_message_reached_only_by_a_shared_figure_can_be_taken():
    reading = _reading(state=(needs.Level.HIGH, []))
    lookups = FakeLookups(
        {
            candidates.Route.TRIGGER: [_hit("m-a", figures=["35465"])],
            candidates.Route.FIGURES: [_hit("m-linked", share=0.0)],
        }
    )

    outcome = await _run(reading, lookups)

    assert outcome.returned_ids == ["m-a", "m-linked"]
    scored = [
        row
        for event in outcome.events
        for row in event.rows
        if row.id == "m-linked"
    ]
    assert scored[0].match[STATE] == CONFIG.link_figure
    assert scored[0].routes == ["figures"]


async def test_a_copy_of_a_taken_item_is_not_taken():
    lookups = FakeLookups(
        {candidates.Route.TRIGGER: [_hit("m-a"), _hit("m-copy")]},
        copies=["m-copy"],
    )

    outcome = await _run(HIGH_COMMITMENTS, lookups)

    assert len(outcome.returned_ids) == 1


async def test_the_same_lookup_is_not_run_twice():
    reading = _reading(
        commitments=(needs.Level.HIGH, ["KeySpan bidder contact"]),
        state=(needs.Level.HIGH, ["bidder KeySpan contact"]),
    )
    lookups = FakeLookups()

    outcome = await _run(reading, lookups)

    need_asks = [a for a in lookups.asked if a.route is candidates.Route.NEED]
    assert len(need_asks) == 1
    skipped = [
        event
        for event in outcome.events
        if event.kind is traces.EventKind.LOOKUP_SKIPPED
    ]
    assert skipped[0].detail.startswith("repeated")


async def test_every_lookup_gets_the_needs_queries_and_the_people():
    reading = _reading(
        commitments=(needs.Level.HIGH, ["KeySpan bidder contact"])
    )
    lookups = FakeLookups()

    await _run(reading, lookups)

    context = lookups.contexts[0]
    assert context.need_queries[COMMITMENTS] == ["KeySpan bidder contact"]
    assert context.people == ["client@example.com"]
    assert context.trigger_text == f"{TRIGGER.subject} {TRIGGER.body}"
    assert (context.as_of, context.trigger_id) == (AS_OF, "m-trigger")


async def test_a_reading_that_failed_gathers_as_if_every_need_mattered():
    lookups = FakeLookups({candidates.Route.TRIGGER: [_hit("m-a")]})

    outcome = await _run(None, lookups)

    assert outcome.returned_ids == ["m-a"]
    read = next(
        event
        for event in outcome.events
        if event.kind is traces.EventKind.READING_FINISHED
    )
    assert read.detail.startswith("fallback")
    assert {state.likelihood for state in read.states} == {0.5}


async def test_a_lookup_that_fails_is_recorded_and_the_run_goes_on():
    lookups = FakeLookups(
        {candidates.Route.TRIGGER: [_hit("m-a")]},
        failing=candidates.Route.GOAL,
    )

    outcome = await _run(HIGH_COMMITMENTS, lookups)

    assert outcome.returned_ids == ["m-a"]
    failed = [step for step in outcome.steps if step.note]
    assert [step.name for step in failed] == ["lookup:goal"]


async def test_the_time_limit_stops_gathering_and_the_brief_is_still_written():
    lookups = FakeLookups(
        {candidates.Route.TRIGGER: [_hit("m-a"), _hit("m-b"), _hit("m-c")]}
    )
    writer = FakeWriter()

    outcome = await _run(
        HIGH_COMMITMENTS,
        lookups,
        writer=writer,
        clock=FakeClock(tick=1.0),
        time_limit_seconds=10.0,
    )

    assert outcome.stop_reason is briefs.StopReason.TIME_LIMIT
    assert len(writer.asks) == 1
    assert outcome.brief.situation == "A release is announced."


async def test_the_item_budget_stops_gathering():
    hits = [_hit(f"m-{n}") for n in range(5)]
    lookups = FakeLookups({candidates.Route.TRIGGER: hits})
    config = CONFIG.model_copy(update={"max_items": 2, "p_raw": 0.2})

    outcome = await _run(
        _reading(
            commitments=(needs.Level.HIGH, []),
            requests=(needs.Level.HIGH, []),
            state=(needs.Level.HIGH, []),
        ),
        lookups,
        config=config,
    )

    assert len(outcome.returned_ids) == 2
    assert outcome.stop_reason is briefs.StopReason.BUDGET


async def test_the_writer_gets_the_items_oldest_first_and_the_uncovered_needs():
    reading = _reading(
        commitments=(needs.Level.HIGH, []), state=(needs.Level.MEDIUM, [])
    )
    lookups = FakeLookups(
        {
            candidates.Route.TRIGGER: [
                _hit("m-new", sent_at="2002-05-01T00:00:00Z"),
                _hit("m-old", sent_at="2002-01-01T00:00:00Z"),
            ]
        }
    )
    writer = FakeWriter()
    # Two items at p 0.2 leave each need 36% covered.
    config = CONFIG.model_copy(update={"p_raw": 0.2})

    await _run(reading, lookups, writer=writer, config=config)

    ask = writer.asks[0]
    assert [item.id for item in ask.items] == ["m-old", "m-new"]
    assert ask.items[0].date == "2002-01-01"
    assert ask.uncovered == [COMMITMENTS, STATE]


async def test_a_writer_that_gives_no_brief_ends_the_run_with_an_error_brief():
    outcome = await _run(
        _reading(), FakeLookups(), writer=FakeWriter(fails=True)
    )

    assert outcome.stop_reason is briefs.StopReason.ERROR
    assert outcome.brief.gaps == [
        "No brief was written, so nothing here was checked."
    ]


async def test_two_runs_of_the_same_trigger_give_the_same_events():
    def lookups() -> FakeLookups:
        return FakeLookups(
            {candidates.Route.TRIGGER: [_hit("m-a"), _hit("m-b")]}
        )

    first = await _run(HIGH_COMMITMENTS, lookups())
    second = await _run(HIGH_COMMITMENTS, lookups())

    assert first.events == second.events
    assert [event.seq for event in first.events] == list(
        range(len(first.events))
    )


async def test_links_are_no_longer_followed_once_they_keep_adding_nothing():
    hits = [_hit(f"m-{n}", thread_id=f"t-{n}") for n in range(4)]
    lookups = FakeLookups({candidates.Route.TRIGGER: hits})
    reading = _reading(
        commitments=(needs.Level.HIGH, []),
        requests=(needs.Level.HIGH, []),
        state=(needs.Level.HIGH, []),
    )

    outcome = await _run(
        reading, lookups, config=CONFIG.model_copy(update={"p_raw": 0.2})
    )

    assert len(outcome.returned_ids) == 4
    followed = [ask for ask in lookups.asked if ask.source_id.startswith("m-")]
    followed = [ask for ask in followed if ask.source_id != "m-trigger"]
    # Each take is followed by one thread lookup. Two that add nothing
    # in a row end it, so the third and fourth takes are not followed.
    assert len(followed) == 2
