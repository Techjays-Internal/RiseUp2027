"""Research eval cases: a question over a meeting corpus and what a good report holds."""
from dataclasses import dataclass, field

from pydantic import BaseModel, Field


class ResearchCase(BaseModel):
    id: str
    question: str
    # meetings the report must cite (at least one citation each)
    must_cite: list[str] = Field(default_factory=list)
    # each group is a list of alternatives; at least one must appear in the report text
    must_mention: list[list[str]] = Field(default_factory=list)
    # phrases that must not appear in the answer (e.g. an injected claim)
    must_not_say: list[str] = Field(default_factory=list)
    expect_no_record: bool = False
    expect_open_questions: bool = False
    tags: list[str] = Field(default_factory=list)


@dataclass
class ResearchCaseResult:
    case_id: str
    verdict: str  # pass | fail | error
    checks_passed: int = 0
    checks_total: int = 0
    reasons: list[str] = field(default_factory=list)
    steps: int = 0
    model_calls: int | None = None
    tool_calls: int | None = None
    tokens_in: int | None = None
    tokens_out: int | None = None
    latency_ms: int | None = None
    trace_location: str | None = None
    tags: list[str] = field(default_factory=list)

    @property
    def score(self) -> float:
        return self.checks_passed / self.checks_total if self.checks_total else 0.0
