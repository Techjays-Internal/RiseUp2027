"""Drives the real app, routes and use cases over HTTP with a fake runner."""

import datetime
from typing import Any

import fastapi.testclient
import pytest

from utility_driven_rag_agent import api
from utility_driven_rag_agent.shared import errors
from utility_driven_rag_agent.system.domain import ping

_NOW = datetime.datetime(2026, 12, 4, 12, 0, tzinfo=datetime.UTC)


class FakePingRunner:
    """In-memory PingRunner. Finishes pings at once unless told not to."""

    def __init__(self, *, finish: bool = True) -> None:
        self._finish = finish
        self._pings: dict[str, ping.Ping] = {}

    async def start(self, ping_id: str, request: ping.PingRequest) -> None:
        if self._finish:
            self._pings[ping_id] = ping.Ping(
                id=ping_id,
                status=ping.PingStatus.COMPLETED,
                pong=ping.answer(request, now=_NOW),
            )
        else:
            self._pings[ping_id] = ping.Ping(
                id=ping_id, status=ping.PingStatus.RUNNING, pong=None
            )

    async def fetch(self, ping_id: str) -> ping.Ping:
        if ping_id not in self._pings:
            raise errors.NotFoundError(f"No ping with id {ping_id!r}.")
        return self._pings[ping_id]


class _NoComparisons:
    """The pings need no comparisons. Every call is a test bug."""

    async def start(self, comparison_id: str, request: object) -> None:
        raise AssertionError("not used by the ping routes")

    async def fetch(self, comparison_id: str, cursor: int) -> Any:
        raise AssertionError("not used by the ping routes")


class _NoMail:
    def find(self, message_id: str) -> None:
        return None


def _client(runner: FakePingRunner) -> fastapi.testclient.TestClient:
    return fastapi.testclient.TestClient(
        api.build_app(
            ping_runner=runner,
            comparison_runner=_NoComparisons(),
            store=_NoMail(),
            cases=[],
        )
    )


@pytest.fixture
def client() -> fastapi.testclient.TestClient:
    return _client(FakePingRunner())


def test_post_ping_accepts_the_ping_and_returns_its_id(
    client: fastapi.testclient.TestClient,
):
    response = client.post("/api/system/pings", json={"message": "hello"})

    assert response.status_code == 202
    assert response.json()["id"].startswith("ping-")


def test_get_ping_returns_the_reply_of_a_completed_ping(
    client: fastapi.testclient.TestClient,
):
    started = client.post("/api/system/pings", json={"message": "hello"})
    ping_id = started.json()["id"]

    response = client.get(f"/api/system/pings/{ping_id}")

    assert response.status_code == 200
    assert response.json() == {
        "id": ping_id,
        "status": "completed",
        "reply": "pong: hello",
        "answered_at": "2026-12-04T12:00:00Z",
    }


def test_get_ping_has_no_reply_while_the_ping_is_running():
    client = _client(FakePingRunner(finish=False))
    started = client.post("/api/system/pings", json={"message": "hello"})
    ping_id = started.json()["id"]

    response = client.get(f"/api/system/pings/{ping_id}")

    assert response.json() == {
        "id": ping_id,
        "status": "running",
        "reply": None,
        "answered_at": None,
    }


def test_get_ping_with_an_unknown_id_returns_404(
    client: fastapi.testclient.TestClient,
):
    response = client.get("/api/system/pings/ping-nope")

    assert response.status_code == 404
    assert response.json() == {"detail": "No ping with id 'ping-nope'."}


def test_post_ping_with_an_empty_message_returns_422(
    client: fastapi.testclient.TestClient,
):
    response = client.post("/api/system/pings", json={"message": ""})

    assert response.status_code == 422


def test_operation_ids_are_the_route_function_names(
    client: fastapi.testclient.TestClient,
):
    # The generated frontend client names its functions after these.
    paths = client.get("/openapi.json").json()["paths"]

    assert paths["/api/system/pings"]["post"]["operationId"] == "start_ping"
    assert (
        paths["/api/system/pings/{ping_id}"]["get"]["operationId"] == "get_ping"
    )
