"""Request and response shapes of the system routes.

These are the HTTP contract. They are separate classes from the domain
models, so the API changes only when this file changes. Two small things
are shared with the domain on purpose: the status values and the message
length limit.
"""

import datetime
from typing import Self

import pydantic

from utility_driven_rag_agent.system.domain import ping


class StartPingRequest(pydantic.BaseModel):
    """Body of `POST /pings`."""

    message: str = pydantic.Field(
        min_length=1, max_length=ping.MAX_MESSAGE_LENGTH
    )


class PingStarted(pydantic.BaseModel):
    """Answer to `POST /pings`: the id to fetch the result with."""

    id: str


class PingView(pydantic.BaseModel):
    """Answer to `GET /pings/{ping_id}`."""

    id: str
    status: ping.PingStatus
    reply: str | None
    answered_at: datetime.datetime | None

    @classmethod
    def from_domain(cls, found: ping.Ping) -> Self:
        """Builds the response for a ping."""
        return cls(
            id=found.id,
            status=found.status,
            reply=found.pong.reply if found.pong else None,
            answered_at=found.pong.answered_at if found.pong else None,
        )
