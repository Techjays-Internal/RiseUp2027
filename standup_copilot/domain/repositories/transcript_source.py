"""Transcript source abstraction."""
from abc import ABC, abstractmethod
from datetime import date

from standup_copilot.domain.entities.meeting_transcript import FetchResult


class SourceAuthError(Exception):
    """The source's authorisation is broken (token revoked/expired, consent
    blocked). The whole run must stop; implementations subclass it."""


class TranscriptSource(ABC):
    """Contract for implementations:

    * Neither method may raise because of a single bad message; report it as a
      ``FetchProblem`` instead. Raising is reserved for whole-call failures
      (network), which the caller handles, and for ``SourceAuthError``, which
      the caller propagates.
    * A message that could not be reached because of a transient outage
      (offline, timeout, HTTP 429/5xx) is a ``FetchProblem`` of kind
      ``"unavailable"``: it says nothing about the message itself.
    * Ids the source dropped by its own title filter are listed in
      ``FetchResult.filtered_ids`` (never read further).
    * Transcripts are sorted by (meeting_date, email_time). Titles are never filtered.
    """

    @abstractmethod
    def fetch_new(self, since: date, exclude_ids: set[str]) -> FetchResult:
        """Items for emails *received* on or after ``since`` (Gmail ``after:``),
        minus ``exclude_ids``.

        ``since`` filters on the email received date, not on ``meeting_date``.
        """

    @abstractmethod
    def fetch_ids(self, ids: set[str]) -> FetchResult:
        """Items for exactly these ids, regardless of date.

        Ids that can't be found (e.g. a deleted email) are left out of the
        result, never raised for.
        """
