"""Reads back the steps of a finished run, for trajectory checks."""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class TraceStep:
    kind: str  # model | tool | submit | error
    name: str
    input: Any = None
    output: Any = None
    error: str | None = None


class TraceReader(ABC):
    @abstractmethod
    def steps(self, location: str) -> list[TraceStep]:
        """The run's steps in order; [] when the trace can't be read."""
