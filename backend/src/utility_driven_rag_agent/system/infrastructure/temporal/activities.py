"""Activities: the steps of a workflow that touch the outside world."""

from collections.abc import Callable
import datetime

from temporalio import activity

from utility_driven_rag_agent.system.domain import ping


class PingActivities:
    """The activities of the ping workflow, with what they need to work.

    `worker.py` builds this once and hands it its dependencies. A real
    context takes a `ChatModel` or a repository here the same way, so an
    activity never reaches for a global.
    """

    def __init__(self, clock: Callable[[], datetime.datetime]) -> None:
        """Initializes the activities.

        Args:
            clock: Returns the current time.
        """
        self._clock = clock

    @activity.defn
    async def answer_ping(self, request: ping.PingRequest) -> ping.Pong:
        """Answers a ping. Reads the clock, which a workflow must not do."""
        return ping.answer(request, now=self._clock())
