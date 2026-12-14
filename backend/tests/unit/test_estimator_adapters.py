import json
from typing import Any

import httpx
import pytest

from utility_driven_rag_agent.gathering.application import controller
from utility_driven_rag_agent.gathering.application import gathering_service
from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import needs
from utility_driven_rag_agent.gathering.domain import traces
from utility_driven_rag_agent.gathering.infrastructure import estimator_adapters
from utility_driven_rag_agent.gathering.infrastructure import pipeline_adapters

OWNER = "owner@example.com"
MODEL = "d3:9b"
DIGEST = "sha256:aaaa"
MEMORY = "NOTES FROM MEMORY\n- Boston Gas asked for 35,465 dth (m-07)."

TRIGGER = mail.Message(
    id="m-90",
    thread_id="t-90",
    sent_at="2002-02-01T09:00:00Z",
    sender="pipeline@example.com",
    to=(OWNER,),
    cc=(),
    subject="Capacity release",
    body="Please release 35,679 Dth/d to Boston Gas from July 1.",
    quoted="",
)

FIVE = {
    "commitments": 0.81,
    "requests": 0.4,
    "state": 0.93,
    "tone": 0.05,
    "background": 0.2,
}


def _request(**changes: Any) -> gathering_service.RunRequest:
    fields: dict[str, Any] = {
        "trigger": TRIGGER.id,
        "trigger_message": TRIGGER,
        "goal": "What must be known first?",
        "as_of": TRIGGER.sent_at,
        "max_steps": 6,
        "time_limit_seconds": 120.0,
    }
    return gathering_service.RunRequest(**(fields | changes))


def _reply(
    answers: dict[str, Any] | None = None, **more: Any
) -> dict[str, Any]:
    given = {
        name: {"type": "noul", "noul": value} for name, value in FIVE.items()
    }
    return {
        "model": MODEL,
        "answers": given | (answers or {}),
        "usage": {"input_tokens": 1740, "output_tokens": 5},
    } | more


class Server:
    """Stands in for Ollama: records what it is sent, answers as told."""

    def __init__(
        self,
        reply: Any = None,
        *,
        status: int = 200,
        text: str | None = None,
        error: Exception | None = None,
    ) -> None:
        self.sent: list[tuple[str, dict[str, Any]]] = []
        self._reply = _reply() if reply is None else reply
        self._status = status
        self._text = text
        self._error = error

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.sent.append((str(request.url), json.loads(request.content)))
        if self._error is not None:
            raise self._error
        if self._text is not None:
            return httpx.Response(self._status, text=self._text)
        return httpx.Response(self._status, json=self._reply)

    def estimator(self) -> estimator_adapters.SystemOneEstimator:
        return estimator_adapters.SystemOneEstimator(
            MODEL,
            "http://ollama.test:11434/v1",
            owner=OWNER,
            client=httpx.AsyncClient(
                transport=httpx.MockTransport(self._handle)
            ),
        )


async def _ask(server: Server, memory: str = MEMORY) -> controller.Estimated:
    estimator = server.estimator()
    return await estimator.estimate(
        estimator.compose(_request(), memory), seconds=30.0
    )


# --- What is sent -------------------------------------------------------------


def test_the_request_text_is_the_writers_trigger_and_memory_plus_questions():
    prompt = estimator_adapters.compose(_request(), MEMORY, owner=OWNER)

    # The trigger and the notes to the character, as the writer reads them.
    assert pipeline_adapters.trigger_shown(_request()) in prompt
    assert "GOAL: What must be known first?" in prompt
    assert MEMORY in prompt
    for kind, question in estimator_adapters.QUESTIONS.items():
        assert f"- {kind.value}: {question}" in prompt
    assert set(estimator_adapters.QUESTIONS) == set(needs.NeedKind)
    # The questions come last, and are taken off again before sending.
    state = estimator_adapters.state_of(prompt)
    assert state is not None
    assert prompt.startswith(state)
    assert "QUESTIONS" not in state
    assert estimator_adapters.state_of("some other text") is None


def test_no_memory_gives_no_memory_block():
    prompt = estimator_adapters.compose(_request(), "", owner=OWNER)

    assert "NOTES FROM MEMORY" not in prompt
    assert estimator_adapters.state_of(prompt) is not None


async def test_one_request_asks_five_yes_no_questions_about_one_text():
    server = Server()

    await _ask(server)

    assert len(server.sent) == 1
    url, sent = server.sent[0]
    assert url == "http://ollama.test:11434/v1/systemone"
    assert sent["model"] == MODEL
    assert MEMORY in sent["state"]
    assert "QUESTIONS" not in sent["state"]
    assert set(sent["questions"]) == set(FIVE)
    for kind, question in estimator_adapters.QUESTIONS.items():
        assert sent["questions"][kind.value] == {
            "type": "noul",
            "instructions": question,
        }
    # The API has no generation settings, and none is sent.
    assert set(sent) == {"model", "state", "questions"}


async def test_the_last_request_of_a_batch_can_unload_the_model():
    server = Server()
    estimator = server.estimator()

    await estimator.estimate(
        estimator.compose(_request(), MEMORY), seconds=30.0, keep_alive=0
    )

    assert server.sent[0][1]["keep_alive"] == 0


# --- What comes back ----------------------------------------------------------


async def test_the_five_probabilities_are_taken_as_they_come():
    got = await _ask(Server())

    assert got.likelihood == {
        needs.NeedKind.COMMITMENTS: 0.81,
        needs.NeedKind.REQUESTS: 0.4,
        needs.NeedKind.STATE: 0.93,
        needs.NeedKind.TONE: 0.05,
        needs.NeedKind.BACKGROUND: 0.2,
    }
    assert (got.requests, got.input_tokens, got.output_tokens) == (1, 1740, 5)
    assert got.batched is False
    assert got.detail == ""
    step = got.step
    assert step is not None
    assert (step.kind, step.name) == (
        traces.StepKind.MODEL,
        controller.ESTIMATE,
    )
    assert step.result == {"likelihood": FIVE}
    assert (step.input_tokens, step.output_tokens) == (1740, 5)


@pytest.mark.parametrize(
    ("answers", "why"),
    [
        ({"tone": None}, "no yes/no answer for tone"),
        (
            {"state": {"type": "choice", "choice": "yes"}},
            "no yes/no answer for state",
        ),
        (
            {"requests": {"type": "noul", "noul": 1.2}},
            "the answer for requests is no probability",
        ),
        (
            {"requests": {"type": "noul", "noul": -0.1}},
            "the answer for requests is no probability",
        ),
        (
            {"commitments": {"type": "noul", "noul": True}},
            "the answer for commitments is no probability",
        ),
        (
            {"background": {"type": "noul", "noul": "high"}},
            "the answer for background is no probability",
        ),
        (
            {"background": {"type": "noul"}},
            "the answer for background is no probability",
        ),
    ],
)
async def test_a_reply_that_is_not_five_probabilities_gives_none_of_them(
    answers: dict[str, Any], why: str
):
    got = await _ask(Server(_reply(answers)))

    # Not four good numbers and a guess: no advice at all.
    assert got.likelihood is None
    assert got.detail == why
    # The request was made: it is charged.
    assert (got.requests, got.input_tokens) == (1, 1740)
    assert got.step is not None
    assert got.step.result == {"error": why}


async def test_a_reply_without_answers_gives_no_likelihoods():
    got = await _ask(Server({"model": MODEL}))

    assert got.likelihood is None
    assert got.detail == "the reply holds no answers"
    assert (got.requests, got.input_tokens, got.output_tokens) == (1, 0, 0)


async def test_an_input_the_model_cannot_hold_is_refused_and_said():
    server = Server({"error": "prompt exceeds the context window"}, status=400)

    got = await _ask(server)

    assert got.likelihood is None
    assert got.detail.startswith("status 400: ")
    assert "context window" in got.detail
    assert got.requests == 1


async def test_a_server_error_gives_no_likelihoods_and_is_charged():
    # Seen live for a text a little over the context: 500, not 400.
    server = Server({"error": "Context size has been exceeded."}, status=500)

    got = await _ask(server)

    assert got.likelihood is None
    assert got.detail.startswith("status 500: ")
    assert got.requests == 1
    assert got.step is not None
    assert got.step.note == "no likelihoods"


async def test_a_model_that_is_not_there_gives_no_likelihoods():
    got = await _ask(Server({"error": "model not found"}, status=404))

    assert got.likelihood is None
    assert got.detail.startswith("status 404: ")


async def test_a_request_that_times_out_gives_no_likelihoods():
    got = await _ask(Server(error=httpx.ReadTimeout("too slow")))

    assert got.likelihood is None
    assert got.detail == "ReadTimeout: too slow"
    assert got.requests == 1
    assert got.step is not None
    assert got.step.note == "no likelihoods"


async def test_a_server_that_is_down_gives_no_likelihoods():
    got = await _ask(Server(error=httpx.ConnectError("refused")))

    assert got.likelihood is None
    assert got.detail == "ConnectError: refused"


async def test_a_reply_that_is_not_json_gives_no_likelihoods():
    got = await _ask(Server(text="<html>busy</html>"))

    assert got.likelihood is None
    assert got.detail.startswith("JSONDecodeError")


async def test_text_that_was_not_composed_here_is_not_sent():
    server = Server()

    got = await server.estimator().estimate("just a text", seconds=30.0)

    assert server.sent == []
    assert got.likelihood is None
    assert got.requests == 0
    assert got.step is None


# --- A batch made before the runs ---------------------------------------------


def _entry(
    request: gathering_service.RunRequest,
    memory: str = MEMORY,
    *,
    repetition: int = 1,
    digest: str = DIGEST,
    likelihood: dict[needs.NeedKind, float] | None = None,
    detail: str = "",
    reworded: tuple[str, str] | None = None,
) -> estimator_adapters.Entry:
    prompt = estimator_adapters.compose(request, memory, owner=OWNER)
    if reworded is not None:
        # An answer made when a question was worded another way.
        assert reworded[0] in prompt
        prompt = prompt.replace(*reworded)
    return estimator_adapters.Entry(
        case_id="A1",
        trigger_id=TRIGGER.id,
        as_of=request.as_of,
        binding=estimator_adapters.binding(
            prompt,
            as_of=request.as_of,
            model=MODEL,
            model_digest=digest,
            repetition=repetition,
        ),
        input_sha256=controller.fingerprint(prompt),
        memory_digest="md-1",
        likelihood=(
            likelihood
            if likelihood is not None or detail
            else {needs.NeedKind(name): value for name, value in FIVE.items()}
        ),
        detail=detail,
        input_tokens=1740,
        output_tokens=5,
        seconds=0.41,
    )


def _batch(
    *entries: estimator_adapters.Entry,
    repetition: int = 1,
    digest: str = DIGEST,
) -> estimator_adapters.Batch:
    return estimator_adapters.Batch(
        model=MODEL,
        model_digest=digest,
        ollama_version="0.40.21",
        context_tokens=estimator_adapters.CONTEXT_TOKENS,
        snapshot="dev-500-v7",
        repetition=repetition,
        started_at="2026-12-18T03:00:00Z",
        startup_seconds=55.4,
        wall_seconds=60.0,
        entries=entries,
    )


async def _from_batch(
    batch: estimator_adapters.Batch,
    request: gathering_service.RunRequest,
    memory: str = MEMORY,
    *,
    model: str | None = None,
    model_digest: str | None = None,
    repetition: int | None = None,
) -> controller.Estimated:
    estimator = estimator_adapters.BatchedEstimator(
        batch,
        owner=OWNER,
        model=model,
        model_digest=model_digest,
        repetition=repetition,
    )
    return await estimator.estimate(
        estimator.compose(request, memory), seconds=30.0
    )


async def test_a_run_gets_the_answer_made_for_its_own_request():
    got = await _from_batch(_batch(_entry(_request())), _request())

    assert got.likelihood is not None
    assert got.likelihood[needs.NeedKind.STATE] == 0.93
    # Charged to this run as its own request, with its own time.
    assert (got.requests, got.input_tokens, got.output_tokens) == (1, 1740, 5)
    assert got.seconds == 0.41
    # Made earlier: its time is not this run's waiting time.
    assert got.batched is True
    step = got.step
    assert step is not None
    assert step.arguments["repetition"] == 1
    assert step.arguments["model_digest"] == DIGEST


def test_the_batched_estimator_composes_what_the_live_one_does():
    live = Server().estimator()
    batched = estimator_adapters.BatchedEstimator(_batch(), owner=OWNER)

    assert batched.compose(_request(), MEMORY) == live.compose(
        _request(), MEMORY
    )
    assert batched.model_name == live.model_name
    assert batched.output_tokens == live.output_tokens


@pytest.mark.parametrize(
    "what",
    [
        "input",
        "goal",
        "cutoff",
        "slice",
        "questions",
        "model version",
        "repetition",
    ],
)
async def test_an_answer_made_for_something_else_is_never_used(what: str):
    made_for = _request()
    asked, memory = made_for, MEMORY
    batch = _batch(_entry(made_for))
    if what == "input":
        other = TRIGGER.model_copy(update={"body": "Please release 1 Dth."})
        asked = _request(trigger_message=other)
    elif what == "goal":
        asked = _request(goal="Who must be told?")
    elif what == "cutoff":
        asked = _request(as_of="2002-01-15T00:00:00Z")
    elif what == "slice":
        memory = MEMORY + "\n- Sithe owes an imbalance (m-08)."
    elif what == "questions":
        asked_then = estimator_adapters.QUESTIONS[needs.NeedKind.REQUESTS]
        batch = _batch(
            _entry(made_for, reworded=(asked_then, "Is a request open?"))
        )
    elif what == "model version":
        batch = _batch(_entry(made_for), digest="sha256:bbbb")
    elif what == "repetition":
        batch = _batch(_entry(made_for), repetition=2)

    got = await _from_batch(batch, asked, memory)

    assert got.likelihood is None
    assert got.detail == "the batch holds no answer made for this input"
    # Nothing was sent for this run: nothing is charged to it.
    assert (got.requests, got.input_tokens, got.seconds) == (0, 0, 0.0)
    assert got.step is not None
    assert got.step.note == "no likelihoods"


async def test_a_failed_request_of_the_batch_stays_failed_and_charged():
    failed = _entry(_request(), detail="status 400: too long")

    got = await _from_batch(_batch(failed), _request())

    assert got.likelihood is None
    assert got.detail == "status 400: too long"
    # The request was made for this run: it is charged.
    assert (got.requests, got.input_tokens) == (1, 1740)
    assert got.batched is True


def test_every_part_of_what_an_answer_is_bound_to_changes_the_binding():
    def bound(**changes: Any) -> str:
        fields: dict[str, Any] = {
            "as_of": "2002-02-01T09:00:00Z",
            "model": MODEL,
            "model_digest": DIGEST,
            "repetition": 1,
        }
        return estimator_adapters.binding("the prompt", **(fields | changes))

    values = {
        bound(),
        estimator_adapters.binding(
            "the prompt.",
            as_of="2002-02-01T09:00:00Z",
            model=MODEL,
            model_digest=DIGEST,
            repetition=1,
        ),
        bound(as_of=None),
        bound(model="tev1:4b"),
        bound(model_digest="sha256:bbbb"),
        bound(repetition=2),
    }

    assert len(values) == 6
    assert bound() == bound()


def test_a_batch_survives_being_saved_and_read():
    batch = _batch(_entry(_request()))

    again = estimator_adapters.Batch.model_validate_json(
        batch.model_dump_json()
    )

    assert again == batch
    assert list(estimator_adapters.entries_by_case(again)) == ["A1"]


# --- After the CP3 review: the run says what it is ----------------------------


def _whole_batch(repetition: int = 1) -> estimator_adapters.Batch:
    """A batch whose header and entries agree: made for one repetition."""
    return _batch(
        _entry(_request(), repetition=repetition), repetition=repetition
    )


async def test_a_run_reads_the_batch_made_for_what_it_is():
    got = await _from_batch(
        _whole_batch(),
        _request(),
        model=MODEL,
        model_digest=DIGEST,
        repetition=1,
    )

    assert got.likelihood is not None
    assert got.requests == 1
    step = got.step
    assert step is not None
    assert (step.arguments["model"], step.arguments["repetition"]) == (MODEL, 1)


@pytest.mark.parametrize(
    ("asked", "said"),
    [
        (
            {"repetition": 2},
            "the batch was made for repetition 1, and this run has 2",
        ),
        (
            {"model": "d3:other"},
            f"the batch was made for model {MODEL}, and this run has d3:other",
        ),
        (
            {"model_digest": "sha256:bbbb"},
            f"the batch was made for model version {DIGEST}, and this run "
            "has sha256:bbbb",
        ),
        (
            {"model_digest": ""},
            f"the batch was made for model version {DIGEST}, and this run "
            "has unknown",
        ),
    ],
)
async def test_a_batch_made_for_another_run_gives_it_nothing(
    asked: dict[str, object], said: str
):
    what = {"model": MODEL, "model_digest": DIGEST, "repetition": 1} | asked

    got = await _from_batch(_whole_batch(), _request(), **what)  # type: ignore[arg-type]

    # The batch is sound and holds an answer for this very input. It
    # was made for another model, version or repetition: not read.
    assert got.likelihood is None
    assert got.detail == said
    assert (got.requests, got.input_tokens, got.seconds) == (0, 0, 0.0)
    step = got.step
    assert step is not None
    assert step.note == "no likelihoods"
    # The step says what the run is, and what the batch was made for.
    assert step.arguments["model"] == what["model"]
    assert step.arguments["repetition"] == what["repetition"]
    assert step.arguments["batch_model"] == MODEL
    assert step.arguments["batch_repetition"] == 1


@pytest.mark.parametrize(
    ("scores", "why"),
    [
        ({needs.NeedKind.STATE: 0.3}, "no yes/no answer for commitments"),
        (
            {kind: -1.0 for kind in needs.NeedKind},
            "the answer for commitments is no probability",
        ),
        (
            {kind: 0.5 for kind in needs.NeedKind} | {needs.NeedKind.TONE: 1.5},
            "the answer for tone is no probability",
        ),
    ],
)
async def test_a_saved_answer_is_held_to_the_rule_of_a_live_one(
    scores: dict[needs.NeedKind, float], why: str
):
    batch = _batch(_entry(_request(), likelihood=scores))
    # As it is read from its file.
    read = estimator_adapters.Batch.model_validate_json(batch.model_dump_json())

    got = await _from_batch(read, _request())

    assert got.likelihood is None
    assert got.detail == f"the saved answer cannot be used: {why}"
    # The request was made for this run: charged, and marked.
    assert (got.requests, got.input_tokens) == (1, 1740)
    step = got.step
    assert step is not None
    assert step.note == "no likelihoods"
    assert step.result == {"error": got.detail}


def test_the_rule_for_likelihoods_is_one_rule():
    good = {kind: 0.5 for kind in needs.NeedKind}

    assert estimator_adapters.problem(good) == ""
    assert estimator_adapters.problem(good | {needs.NeedKind.STATE: True})
    assert estimator_adapters.problem(
        good | {needs.NeedKind.STATE: float("nan")}
    )
    assert estimator_adapters.problem(good | {needs.NeedKind.STATE: 1.01})
