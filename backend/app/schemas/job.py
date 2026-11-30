from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.agent import AgentReport
from app.schemas.forecast import ForecastResult

JobStatus = Literal["queued", "running", "done", "failed"]
StepKind = Literal["info", "tool_start", "tool_end", "error"]


class JobStep(BaseModel):
    at: datetime
    kind: StepKind
    message: str


class JobCreate(BaseModel):
    dataset_id: str
    notes: str | None = Field(
        None, max_length=1000, description="Optional context from the owner, e.g. 'temple festival tomorrow'"
    )


class Job(BaseModel):
    id: str
    dataset_id: str
    dataset_filename: str | None = None
    status: JobStatus
    notes: str | None = None
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
    steps: list[JobStep] = []
    forecast: ForecastResult | None = None
    report: AgentReport | None = None
    raw_answer: str | None = None
    error: str | None = None


class JobListItem(BaseModel):
    id: str
    dataset_id: str
    dataset_filename: str | None = None
    status: JobStatus
    created_at: datetime
    finished_at: datetime | None = None
    target_date: str | None = None
