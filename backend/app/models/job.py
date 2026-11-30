"""Beanie document for forecast jobs."""

from datetime import datetime

from beanie import Document, PydanticObjectId
from pydantic import BaseModel, Field
from pymongo import DESCENDING, IndexModel

from app.schemas.agent import AgentReport
from app.schemas.forecast import ForecastResult
from app.schemas.job import JobStatus, JobStep
from app.utils.time import utcnow


class JobDocument(Document):
    user_id: PydanticObjectId
    dataset_id: PydanticObjectId
    dataset_filename: str | None = None
    status: JobStatus = "queued"
    notes: str | None = None
    created_at: datetime = Field(default_factory=utcnow)
    started_at: datetime | None = None
    finished_at: datetime | None = None
    steps: list[JobStep] = []
    forecast: ForecastResult | None = None
    report: AgentReport | None = None
    raw_answer: str | None = None
    error: str | None = None

    class Settings:
        name = "jobs"
        indexes = [
            IndexModel([("user_id", 1), ("created_at", DESCENDING)]),
            IndexModel([("dataset_id", 1), ("created_at", DESCENDING)]),
        ]


class JobListView(BaseModel):
    """Projection for the job list: no steps, no full report."""

    id: PydanticObjectId = Field(alias="_id")
    dataset_id: PydanticObjectId
    dataset_filename: str | None = None
    status: JobStatus
    created_at: datetime
    finished_at: datetime | None = None
    target_date: str | None = None

    class Settings:
        projection = {
            "_id": 1,
            "dataset_id": 1,
            "dataset_filename": 1,
            "status": 1,
            "created_at": 1,
            "finished_at": 1,
            "target_date": "$forecast.target_date",
        }
