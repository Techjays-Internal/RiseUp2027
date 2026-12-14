"""An arm weakened on purpose, to check that the graders notice.

A grader that gives a broken agent the same score as the working one
measures nothing. `WeakenedSearch` stands in front of the real search and
switches off one of its two paths, or both. `BareWriter` stands in front
of the real writer and takes its instructions away. Everything else of
the run is the arm as it is: the same memory, ceilings and grading. So
a lower score comes from the part that was weakened and from nothing
else.

A weakened run is a control. It is saved under its control's name and
is never one of the arms that are compared.
"""

from collections.abc import Sequence
import enum

from utility_driven_rag_agent.gathering.application import gathering_service
from utility_driven_rag_agent.gathering.application import pipeline
from utility_driven_rag_agent.gathering.domain import briefs
from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import retrieval
from utility_driven_rag_agent.gathering.infrastructure import agents

# What a bare writer is told in place of its instructions.
BARE_SYSTEM = "You are a helpful assistant."
BARE_INSTRUCTION = "Summarise."


class Control(enum.StrEnum):
    """What of the arm is switched off."""

    # Words only: the path by meaning returns nothing.
    KEYWORD_ONLY = "keyword_only"
    # Meaning only: the path by words returns nothing.
    VECTOR_ONLY = "vector_only"
    # Broken retrieval: both paths return nothing, so no mail is found.
    NO_SEARCH = "no_search"
    # The search is whole. The writer gets the same mail and none of
    # its instructions: what a brief is, what to cite, what to mark.
    BARE_WRITER = "bare_writer"

    @property
    def weakens_search(self) -> bool:
        """Whether this control switches off a path of the search."""
        return self is not Control.BARE_WRITER


class WeakenedSearch:
    """The real search with one path, or both, returning nothing.

    Fetching a mail by id is left alone: it finds nothing new, and a
    switched off path has no id to fetch.
    """

    def __init__(self, real: pipeline.MailSearch, control: Control) -> None:
        """Wraps the real search.

        Args:
            real: The search of the arm as it is.
            control: Which path is switched off.
        """
        self._real = real
        self._control = control

    def by_text(
        self, query: str, eligible: retrieval.Eligibility, limit: int
    ) -> list[retrieval.Hit]:
        """Ranks by words, or returns nothing when that path is off."""
        if self._control in (Control.VECTOR_ONLY, Control.NO_SEARCH):
            return []
        return self._real.by_text(query, eligible, limit)

    def by_vector(
        self,
        vector: Sequence[float],
        eligible: retrieval.Eligibility,
        limit: int,
    ) -> list[retrieval.Hit]:
        """Ranks by meaning, or returns nothing when that path is off."""
        if self._control in (Control.KEYWORD_ONLY, Control.NO_SEARCH):
            return []
        return self._real.by_vector(vector, eligible, limit)

    def fetch(
        self, message_ids: Sequence[str], eligible: retrieval.Eligibility
    ) -> list[mail.Message]:
        """Returns the eligible mails among the ids, as the real one does."""
        return self._real.fetch(message_ids, eligible)


class BareWriter:
    """The real writer, shown the same mail and told almost nothing.

    The system text and the closing instruction are replaced. The
    trigger, the memory and the mail in between are left as they are.
    """

    def __init__(self, real: pipeline.EvidenceWriter) -> None:
        """Wraps the real writer.

        Args:
            real: The writer of the arm as it is.
        """
        self._real = real

    def compose(
        self,
        request: gathering_service.RunRequest,
        blocks: Sequence[str],
        memory: str = "",
    ) -> tuple[str, str]:
        """Returns the real prompt without the writer's instructions."""
        _, prompt = self._real.compose(request, blocks, memory)
        told = agents.write_instruction(briefs.StopReason.FINISHED)
        return BARE_SYSTEM, prompt.removesuffix(told) + BARE_INSTRUCTION

    async def write(
        self, system: str, prompt: str, *, seconds: float, attempts: int = 1
    ) -> pipeline.Written:
        """Sends the input as the real writer does."""
        return await self._real.write(
            system, prompt, seconds=seconds, attempts=attempts
        )
