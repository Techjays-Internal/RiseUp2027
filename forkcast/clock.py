"""Time is an input: everything reads a Clock, only SystemClock reads the wall clock."""

from datetime import datetime, timedelta
from typing import Protocol


class Clock(Protocol):
    def now(self) -> datetime:
        """Current time, always timezone-aware."""
        ...


class SystemClock:
    def now(self) -> datetime:
        return datetime.now().astimezone()


class FakeClock:
    def __init__(self, start: datetime):
        self.set(start)

    def now(self) -> datetime:
        return self._now

    def set(self, dt: datetime) -> None:
        if dt.tzinfo is None:
            raise ValueError("FakeClock needs a timezone-aware datetime")
        self._now = dt

    def advance(self, **delta) -> None:
        self._now = self._now + timedelta(**delta)
