"""Agent engine abstraction and its request/outcome value objects."""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING

from standup_copilot.domain.entities.extraction import Extraction
from standup_copilot.domain.repositories.tracer import Tracer

if TYPE_CHECKING:
    from standup_copilot.domain.usecases.submission_validator import SubmissionValidator
    from standup_copilot.domain.usecases.toolbox import Toolbox


# Prefixes of ``AgentOutcome.error`` shared by every engine and the ingest use case.
# "model unavailable": the gateway could not be reached or was overloaded
# (connection/timeout, HTTP 429/5xx) -- transient, retried without burning attempts.
# "model error": anything else the model call raised or returned (400/401/404,
# malformed replies) -- a genuine failure that counts as an attempt.
MODEL_UNAVAILABLE_PREFIX = "model unavailable"
MODEL_ERROR_PREFIX = "model error"


@dataclass(frozen=True)
class AgentRequest:
    transcript: str
    meeting_date: date
    max_steps: int = 12


@dataclass
class AgentOutcome:
    extraction: Extraction | None
    steps: int
    error: str | None


class AgentEngine(ABC):
    @abstractmethod
    def run(
        self,
        request: AgentRequest,
        toolbox: "Toolbox",
        validator: "SubmissionValidator",
        tracer: Tracer,
    ) -> AgentOutcome:
        """Run the agent. Must never raise for model or transport failures;
        return an outcome with ``error`` set instead."""
