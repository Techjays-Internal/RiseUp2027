from utility_driven_rag_agent.gathering.application import gathering_service
from utility_driven_rag_agent.gathering.domain import briefs
from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import traces


def _message(message_id: str, sent_at: str) -> mail.Message:
    return mail.Message(
        id=message_id,
        thread_id="t-1",
        sent_at=sent_at,
        sender="a@example.com",
        to=("b@example.com",),
        cc=(),
        subject="Rates",
        body="Rates are fixed until December.",
        quoted="",
    )


OLD = _message("m-old", "2002-01-01T00:00:00Z")
TRIGGER = _message("m-trigger", "2002-06-01T00:00:00Z")
LATE = _message("m-late", "2002-07-01T00:00:00Z")


class FakeStore:
    """In-memory MailStore."""

    def __init__(self) -> None:
        self._by_id = {m.id: m for m in (OLD, TRIGGER, LATE)}

    def find(self, message_id: str) -> mail.Message | None:
        return self._by_id.get(message_id)


def _item(*message_ids: str) -> briefs.EvidenceItem:
    return briefs.EvidenceItem(
        claim="Rates are fixed until December.",
        why_it_matters="A reply must not raise them.",
        label=briefs.Label.STATED,
        status=briefs.Status.ACTIVE,
        message_ids=list(message_ids),
    )


class FakeAgent:
    """GatheringAgent that returns a prepared brief and remembers the ask."""

    def __init__(
        self,
        evidence: list[briefs.EvidenceItem],
        returned_ids: list[str],
        *,
        gaps: list[str] | None = None,
        stop_reason: briefs.StopReason = briefs.StopReason.FINISHED,
    ) -> None:
        self._evidence = evidence
        self._returned_ids = returned_ids
        self._gaps = gaps or []
        self._stop_reason = stop_reason
        self.requests: list[gathering_service.RunRequest] = []

    async def gather(
        self, request: gathering_service.RunRequest
    ) -> gathering_service.RunOutcome:
        self.requests.append(request)
        return gathering_service.RunOutcome(
            brief=briefs.Brief(
                situation="A client asks about rates.",
                evidence=self._evidence,
                conflicts=[],
                gaps=self._gaps,
                uncertain=[],
            ),
            stop_reason=self._stop_reason,
            stop_detail="",
            model="fake",
            steps=[
                traces.TraceStep(
                    kind=traces.StepKind.MODEL,
                    name="gatherer",
                    latency_seconds=0.5,
                    input_tokens=100,
                    output_tokens=10,
                ),
                traces.TraceStep(
                    kind=traces.StepKind.TOOL,
                    name="search_mail",
                    latency_seconds=0.1,
                ),
                traces.TraceStep(
                    kind=traces.StepKind.MODEL,
                    name="writer",
                    latency_seconds=0.7,
                    input_tokens=300,
                    output_tokens=40,
                ),
            ],
            returned_ids=self._returned_ids,
            seconds=1.3,
        )


class FakeSink:
    """TraceSink that keeps traces in memory."""

    def __init__(self) -> None:
        self.written: list[traces.Trace] = []

    def write(self, trace: traces.Trace) -> str:
        self.written.append(trace)
        return f"memory/{trace.run_id}"


def _service(
    agent: FakeAgent, sink: FakeSink | None = None
) -> gathering_service.GatheringService:
    return gathering_service.GatheringService(
        FakeStore(),
        agent,
        sink or FakeSink(),
        max_steps=8,
        time_limit_seconds=120.0,
    )


async def test_a_message_trigger_sets_as_of_to_that_messages_time():
    agent = FakeAgent([], [])

    result = await _service(agent).run("m-trigger")

    assert agent.requests[0].as_of == TRIGGER.sent_at
    assert agent.requests[0].trigger_message == TRIGGER
    assert result.trace.run.as_of == TRIGGER.sent_at
    assert result.trace.trigger_id == "m-trigger"


async def test_an_explicit_as_of_wins_over_the_messages_time():
    agent = FakeAgent([], [])

    await _service(agent).run("m-trigger", as_of="2002-03-01T00:00:00Z")

    assert agent.requests[0].as_of == "2002-03-01T00:00:00Z"


async def test_a_free_text_trigger_has_no_message_and_no_as_of():
    agent = FakeAgent([], [])

    result = await _service(agent).run("Are the rates still fixed?")

    assert agent.requests[0].trigger_message is None
    assert agent.requests[0].as_of is None
    assert result.trace.trigger_id is None


async def test_the_run_limits_are_passed_to_the_agent():
    agent = FakeAgent([], [])

    await _service(agent).run("m-trigger", goal="Reply accurately.")

    assert agent.requests[0].max_steps == 8
    assert agent.requests[0].time_limit_seconds == 120.0
    assert agent.requests[0].goal == "Reply accurately."


async def test_a_cited_id_that_no_tool_returned_is_dropped_and_recorded():
    agent = FakeAgent(
        [_item("m-old", "m-invented"), _item("m-trigger")], ["m-old"]
    )

    result = await _service(agent).run("m-trigger")

    assert [i.message_ids for i in result.trace.brief.evidence] == [["m-old"]]
    assert result.trace.run.dropped_ids == ["m-invented", "m-trigger"]
    assert result.trace.run.dropped_items == 1


async def test_a_gap_that_only_says_none_is_not_kept_as_a_gap():
    agent = FakeAgent([], [], gaps=["None", "No record of the new rate."])

    result = await _service(agent).run("m-trigger")

    assert result.trace.brief.gaps == ["No record of the new rate."]


async def test_run_facts_count_calls_and_tokens_from_the_steps():
    result = await _service(FakeAgent([], [])).run("m-trigger")

    run = result.trace.run
    assert (run.model_calls, run.tool_calls) == (2, 1)
    assert (run.input_tokens, run.output_tokens) == (400, 50)


async def test_a_returned_message_dated_after_as_of_is_reported_as_late():
    agent = FakeAgent([], ["m-old", "m-late"])

    result = await _service(agent).run("m-trigger")

    assert result.trace.run.late_ids == ["m-late"]


async def test_the_stop_reason_of_an_early_stop_is_kept():
    agent = FakeAgent([], [], stop_reason=briefs.StopReason.MAX_STEPS)

    result = await _service(agent).run("m-trigger")

    assert result.trace.run.stop_reason is briefs.StopReason.MAX_STEPS


async def test_the_trace_is_written_under_the_run_id():
    sink = FakeSink()

    result = await _service(FakeAgent([], []), sink).run("m-trigger")

    assert sink.written == [result.trace]
    assert result.trace_path == f"memory/{result.trace.run_id}"


async def test_every_run_gets_its_own_id():
    service = _service(FakeAgent([], []))

    first = await service.run("m-trigger")
    second = await service.run("m-trigger")

    assert first.trace.run_id != second.trace.run_id


async def test_a_run_can_be_prepared_and_finished_as_two_steps():
    agent, sink = FakeAgent([_item("m-old")], ["m-old"]), FakeSink()
    service = _service(agent, sink)

    prepared = service.prepare("m-trigger", goal="Reply accurately.")
    outcome = await agent.gather(prepared.request)
    result = service.finish(prepared, outcome)

    assert prepared.request.as_of == TRIGGER.sent_at
    assert result.trace.run_id == prepared.run_id
    assert result.trace.started_at == prepared.started_at
    assert result.trace.goal == "Reply accurately."
    assert [i.message_ids for i in result.trace.brief.evidence] == [["m-old"]]
    assert sink.written == [result.trace]


async def test_run_facts_say_which_agent_ran():
    result = await _service(FakeAgent([], [])).run("m-trigger")

    assert result.trace.run.agent == "baseline"
