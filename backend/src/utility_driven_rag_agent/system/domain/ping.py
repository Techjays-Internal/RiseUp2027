"""Ping: the smallest thing that crosses every layer.

Part of the example `system` context. Copy the shape, not the content.
"""

import datetime
import enum

import pydantic

MAX_MESSAGE_LENGTH = 200


class PingStatus(enum.StrEnum):
    """Where a ping run stands."""

    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class PingRequest(pydantic.BaseModel, frozen=True):
    """What the caller sends."""

    message: str = pydantic.Field(min_length=1, max_length=MAX_MESSAGE_LENGTH)


class Pong(pydantic.BaseModel, frozen=True):
    """The answer to a ping."""

    reply: str
    answered_at: datetime.datetime


class Ping(pydantic.BaseModel, frozen=True):
    """A ping run seen from outside: its id, its status and its answer."""

    id: str
    status: PingStatus
    pong: Pong | None


def answer(request: PingRequest, *, now: datetime.datetime) -> Pong:
    """Builds the answer to a ping.

    Args:
        request: The ping to answer.
        now: The time to stamp the answer with. Passed in so this rule stays
            pure and easy to test.

    Returns:
        The pong for this request.
    """
    return Pong(reply=f"pong: {request.message}", answered_at=now)
