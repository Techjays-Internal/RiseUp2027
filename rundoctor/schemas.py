"""Pydantic models: the public diagnosis, and the structured outputs the LLM must produce."""

from typing import Literal

from pydantic import BaseModel, Field

Category = Literal["OCR_MISREAD", "DATE_FORMAT", "POPUP_BLOCKED", "INSUFFICIENT_EVIDENCE"]


class Hypothesis(BaseModel):
    cause: str
    confidence: float = Field(ge=0, le=1)


class Question(BaseModel):
    ask: str
    input: Literal["file", "text"]
    why: str


class Diagnosis(BaseModel):
    """The agent's final answer (the format in CLAUDE.md)."""
    run_id: str
    stage: Literal["preliminary", "confirmed"]
    category: Category
    root_cause: str
    failing_step: int | None
    hypotheses: list[Hypothesis]
    evidence: list[str]
    confidence: float = Field(ge=0, le=1)
    fix: str
    prevention: str
    log_gap: str
    questions: list[Question] = []


# ---- What the LLM returns at each decision point ----

class InvestigateDecision(BaseModel):
    """Investigate stage: which log tool to call next, or move on to diagnose."""
    reason: str
    action: Literal["get_timeline", "get_step", "diagnose"]
    step: int | None = None


class DiagnoseOutput(BaseModel):
    """Diagnose / Re-diagnose stage."""
    reason: str
    category: Category
    failing_step: int | None
    root_cause: str
    hypotheses: list[Hypothesis]
    evidence: list[str]
    confidence: float = Field(ge=0, le=1)
    fix: str
    prevention: str
    log_gap: str
    missing_evidence: str = ""          # what would settle it; added to an abstention's root cause
    screenshots_wanted: list[int] = []  # steps whose screenshot would settle the open question
    questions: list[Question] = []      # what to ask the operator if the run's own evidence isn't enough
