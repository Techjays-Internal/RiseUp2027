"""Ping use cases and the port they need."""

from typing import Protocol
import uuid

from utility_driven_rag_agent.system.domain import ping


class PingRunner(Protocol):
    """Port: something that runs pings in the background."""

    async def start(self, ping_id: str, request: ping.PingRequest) -> None:
        """Starts a ping run under the given id and returns at once."""
        ...

    async def fetch(self, ping_id: str) -> ping.Ping:
        """Returns the current state of a ping run.

        Raises:
            utility_driven_rag_agent.shared.errors.NotFoundError: No ping run
                has this id.
        """
        ...


class PingService:
    """Use cases for pings."""

    def __init__(self, runner: PingRunner) -> None:
        """Initializes the service.

        Args:
            runner: The adapter that runs pings.
        """
        self._runner = runner

    async def start_ping(self, message: str) -> str:
        """Starts a ping and returns its id without waiting for the answer."""
        ping_id = f"ping-{uuid.uuid4()}"
        await self._runner.start(ping_id, ping.PingRequest(message=message))
        return ping_id

    async def get_ping(self, ping_id: str) -> ping.Ping:
        """Returns the current state of a ping.

        Raises:
            utility_driven_rag_agent.shared.errors.NotFoundError: No ping has
                this id.
        """
        return await self._runner.fetch(ping_id)
