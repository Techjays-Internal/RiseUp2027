"""Beanie documents for uploaded sales files.

- DatasetDocument: the cleaned, analysis-ready data + profile + cleaning report.
  Only `status == "ready"` datasets reach charts, plans, TimesFM and chat.
- DatasetRawDocument: the original upload as text, kept so cleaning can run (and re-run).
"""

from datetime import datetime

from beanie import Document, PydanticObjectId
from pydantic import BaseModel, Field
from pymongo import DESCENDING, IndexModel

from app.schemas.dataset import CleaningReport, DatasetProfile, DatasetStatus
from app.utils.time import utcnow

# Old documents have no status: treat "not cleaning and not failed" as ready.
READY_FILTER = {"status": {"$nin": ["cleaning", "failed"]}}


class DatasetDocument(Document):
    user_id: PydanticObjectId
    filename: str
    uploaded_at: datetime = Field(default_factory=utcnow)
    status: DatasetStatus = "ready"
    error: str | None = None
    cleaning: CleaningReport | None = None
    layout: str | None = None
    mapping: dict = {}
    units: dict[str, str] = {}
    profile: DatasetProfile | None = None
    rows: list[dict] = Field(default_factory=list, description="Clean daily rows: date, item, quantity[, wasted]")

    class Settings:
        name = "datasets"
        indexes = [IndexModel([("user_id", 1), ("uploaded_at", DESCENDING)])]


class DatasetMeta(BaseModel):
    """Projection without `rows`, for summaries and lists."""

    id: PydanticObjectId = Field(alias="_id")
    filename: str
    uploaded_at: datetime
    status: DatasetStatus = "ready"
    error: str | None = None
    cleaning: CleaningReport | None = None
    layout: str | None = None
    mapping: dict = {}
    units: dict[str, str] = {}
    profile: DatasetProfile | None = None


class DatasetRawDocument(Document):
    """The upload exactly as received (all cells as text), one per dataset."""

    dataset_id: PydanticObjectId
    user_id: PydanticObjectId
    filename: str
    csv: str
    rows: int
    columns: list[str]
    created_at: datetime = Field(default_factory=utcnow)

    class Settings:
        name = "dataset_raw"
        indexes = [IndexModel([("dataset_id", 1)], unique=True)]
