"""Drives the gathering routes over HTTP with a fake comparison runner."""

from typing import Any

import fastapi.testclient
import pytest

from utility_driven_rag_agent import api
from utility_driven_rag_agent.gathering.application import comparison_service
from utility_driven_rag_agent.gathering.domain import comparisons
from utility_driven_rag_agent.gathering.domain import grading
from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import traces
from utility_driven_rag_agent.shared import errors

TRIGGER = mail.Message(
    id="m-trigger",
    thread_id="t-1",
    sent_at="2002-05-01T10:00:00Z",
    sender="lead@example.com",
    to=("owner@example.com",),
    cc=(),
    subject="Renewal terms",
    body="Pipeline rates changed again.",
    quoted="",
)

CASE = grading.Case(
    case_id="T1",
    behaviour="A",
    trigger_id="m-trigger",
    as_of="2002-05-01T10:00:00Z",
    goal="What must be known about the rates?",
    critical_ids=["m-rates"],
    critical_groups=[["m-rates"]],
    superseded_ids=[],
    noise_ids=[],
    expect_gap=False,
    expect_conflict=False,
    expect_no_gathering=False,
    quotes={},
    verified_by="test",
    notes="",
)


def _event(seq: int) -> traces.RunEvent:
    return traces.RunEvent(
        seq=seq,
        at_seconds=float(seq),
        agent="baseline",
        kind=traces.EventKind.STEP_STARTED,
        name="gatherer",
    )


class FakeComparisonRunner:
    """In-memory ComparisonRunner: every comparison has three events."""

    def __init__(self) -> None:
        self.started: dict[str, comparisons.ComparisonRequest] = {}

    async def start(
        self, comparison_id: str, request: comparisons.ComparisonRequest
    ) -> None:
        self.started[comparison_id] = request

    async def fetch(
        self, comparison_id: str, cursor: int
    ) -> comparison_service.Comparison:
        if comparison_id not in self.started:
            raise errors.NotFoundError(f"No comparison {comparison_id!r}.")
        events = [_event(0), _event(1), _event(2)]
        return comparison_service.Comparison(
            id=comparison_id,
            status=comparisons.ComparisonStatus.RUNNING,
            progress=comparison_service.Progress(
                phase=comparisons.Phase.BASELINE,
                events=events[cursor:],
                next_cursor=len(events),
            ),
        )


class FakeMail:
    def find(self, message_id: str) -> mail.Message | None:
        return TRIGGER if message_id == TRIGGER.id else None


class _NoPings:
    async def start(self, ping_id: str, request: object) -> None:
        raise AssertionError("not used by the gathering routes")

    async def fetch(self, ping_id: str) -> Any:
        raise AssertionError("not used by the gathering routes")


@pytest.fixture
def runner() -> FakeComparisonRunner:
    return FakeComparisonRunner()


@pytest.fixture
def client(runner: FakeComparisonRunner) -> fastapi.testclient.TestClient:
    return fastapi.testclient.TestClient(
        api.build_app(
            ping_runner=_NoPings(),
            comparison_runner=runner,
            store=FakeMail(),
            cases=[CASE],
        )
    )


def test_the_cases_are_listed_with_the_trigger_they_start_from(
    client: fastapi.testclient.TestClient,
):
    response = client.get("/api/gathering/cases")

    assert response.status_code == 200
    [case] = response.json()
    assert case["case_id"] == "T1"
    assert case["subject"] == "Renewal terms"
    assert case["sender"] == "lead@example.com"
    assert "critical_ids" not in case


def test_a_comparison_of_a_case_is_accepted_and_gets_an_id(
    client: fastapi.testclient.TestClient, runner: FakeComparisonRunner
):
    response = client.post("/api/gathering/comparisons", json={"case_id": "T1"})

    assert response.status_code == 202
    started = runner.started[response.json()["id"]]
    assert started == comparisons.ComparisonRequest(case_id="T1")


def test_a_comparison_of_a_trigger_of_ones_own_keeps_goal_and_as_of(
    client: fastapi.testclient.TestClient, runner: FakeComparisonRunner
):
    body = {"trigger": " m-trigger ", "goal": "Why?", "as_of": ""}

    response = client.post("/api/gathering/comparisons", json=body)

    assert response.status_code == 202
    started = runner.started[response.json()["id"]]
    assert started.trigger == "m-trigger"
    assert started.goal == "Why?"
    assert started.as_of is None


def test_an_unknown_case_is_not_found(client: fastapi.testclient.TestClient):
    response = client.post("/api/gathering/comparisons", json={"case_id": "Z9"})

    assert response.status_code == 404


def test_a_comparison_with_no_case_and_no_trigger_is_refused(
    client: fastapi.testclient.TestClient, runner: FakeComparisonRunner
):
    response = client.post("/api/gathering/comparisons", json={"trigger": " "})

    assert response.status_code == 422
    assert runner.started == {}


def test_a_comparison_is_read_with_the_events_after_the_cursor(
    client: fastapi.testclient.TestClient,
):
    started = client.post("/api/gathering/comparisons", json={"case_id": "T1"})
    comparison_id = started.json()["id"]

    response = client.get(
        f"/api/gathering/comparisons/{comparison_id}", params={"cursor": 2}
    )

    assert response.status_code == 200
    found = response.json()
    assert found["status"] == "running"
    assert found["progress"]["phase"] == "baseline"
    assert [event["seq"] for event in found["progress"]["events"]] == [2]
    assert found["progress"]["next_cursor"] == 3


def test_an_unknown_comparison_is_not_found(
    client: fastapi.testclient.TestClient,
):
    response = client.get("/api/gathering/comparisons/never-started")

    assert response.status_code == 404


def test_a_message_is_returned_whole(client: fastapi.testclient.TestClient):
    response = client.get("/api/gathering/messages/m-trigger")

    assert response.status_code == 200
    assert response.json()["body"] == "Pipeline rates changed again."


def test_an_unknown_message_is_not_found(
    client: fastapi.testclient.TestClient,
):
    response = client.get("/api/gathering/messages/m-nothing")

    assert response.status_code == 404
