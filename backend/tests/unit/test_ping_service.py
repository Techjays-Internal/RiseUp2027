import pytest

from utility_driven_rag_agent.shared import errors
from utility_driven_rag_agent.system.application import ping_service
from utility_driven_rag_agent.system.domain import ping


class FakePingRunner:
    """In-memory PingRunner: remembers what was started, never finishes."""

    def __init__(self) -> None:
        self.started: dict[str, ping.PingRequest] = {}

    async def start(self, ping_id: str, request: ping.PingRequest) -> None:
        self.started[ping_id] = request

    async def fetch(self, ping_id: str) -> ping.Ping:
        if ping_id not in self.started:
            raise errors.NotFoundError(f"No ping with id {ping_id!r}.")
        return ping.Ping(id=ping_id, status=ping.PingStatus.RUNNING, pong=None)


async def test_start_ping_starts_a_run_under_the_id_it_returns():
    runner = FakePingRunner()
    service = ping_service.PingService(runner)

    ping_id = await service.start_ping("hello")

    assert runner.started == {ping_id: ping.PingRequest(message="hello")}


async def test_start_ping_gives_every_ping_its_own_id():
    service = ping_service.PingService(FakePingRunner())

    first = await service.start_ping("hello")
    second = await service.start_ping("hello")

    assert first != second


async def test_get_ping_returns_what_the_runner_reports():
    service = ping_service.PingService(FakePingRunner())
    ping_id = await service.start_ping("hello")

    found = await service.get_ping(ping_id)

    assert found == ping.Ping(
        id=ping_id, status=ping.PingStatus.RUNNING, pong=None
    )


async def test_get_ping_with_an_unknown_id_raises_not_found():
    service = ping_service.PingService(FakePingRunner())

    with pytest.raises(errors.NotFoundError):
        await service.get_ping("ping-that-was-never-started")
