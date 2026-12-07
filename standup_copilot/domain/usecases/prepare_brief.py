"""Prepares the pre-standup brief for one meeting series.

The brief is a research run with a standing question; the research use case it
wraps must be built with a ``ReportValidator`` for ``StandupBrief`` so the flag
rules (kind, two meetings per flag) are enforced before the report is accepted.
"""
from datetime import date
from typing import Protocol

from standup_copilot.domain.repositories.research_engine import ResearchRequest
from standup_copilot.domain.rules.brief_question import brief_question
from standup_copilot.domain.usecases.research_question import ResearchResult

DEFAULT_BRIEF_STEPS = 24


class _Research(Protocol):
    def execute(self, request: ResearchRequest) -> ResearchResult: ...


class PrepareBrief:
    def __init__(self, research: _Research) -> None:
        self._research = research

    def execute(self, meeting_slug: str, today: date,
                max_steps: int = DEFAULT_BRIEF_STEPS) -> ResearchResult:
        if not meeting_slug.strip():
            return ResearchResult(None, error="meeting series is empty")
        return self._research.execute(
            ResearchRequest(brief_question(meeting_slug.strip(), today), today, max_steps))
