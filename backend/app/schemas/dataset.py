from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

DatasetStatus = Literal["cleaning", "ready", "failed"]


class ItemProfile(BaseModel):
    item: str
    unit: str | None = None
    total: float
    daily_mean: float
    daily_min: float
    daily_max: float
    zero_days: int


class DatasetProfile(BaseModel):
    start_date: str
    end_date: str
    days: int
    item_count: int
    has_waste_data: bool
    items: list[ItemProfile]


# ---- cleaning ---------------------------------------------------------------------


class CleaningStep(BaseModel):
    at: datetime
    kind: Literal["info", "tool_start", "tool_end", "error"]
    message: str


class CleaningReport(BaseModel):
    method: Literal["validated", "agent"] | None = Field(
        None, description="validated = file was already clean; agent = the Data Cleaner fixed it"
    )
    issues: list[str] = Field(default_factory=list, description="Problems found in the raw upload")
    actions: list[str] = Field(default_factory=list, description="What was done to fix them")
    summary: str | None = None
    rows_before: int | None = None
    rows_after: int | None = None
    code: str | None = Field(None, description="The cleaning code that produced the final data")
    attempts: int = 0
    steps: list[CleaningStep] = Field(default_factory=list)
    started_at: datetime | None = None
    finished_at: datetime | None = None


# ---- API ------------------------------------------------------------------------------


class DatasetSummary(BaseModel):
    id: str
    filename: str
    uploaded_at: datetime
    status: DatasetStatus = "ready"
    error: str | None = None
    cleaning: CleaningReport | None = None
    layout: str | None = None
    mapping: dict = {}
    start_date: str | None = None
    end_date: str | None = None
    days: int | None = None
    item_count: int | None = None
    has_waste_data: bool = False
    items: list[ItemProfile] = []


class DatasetListItem(BaseModel):
    id: str
    filename: str
    uploaded_at: datetime
    status: DatasetStatus = "ready"
    start_date: str | None = None
    end_date: str | None = None
    days: int | None = None
    item_count: int | None = None


class ItemSeries(BaseModel):
    item: str
    unit: str | None = None
    sold: list[float]
    wasted: list[float] | None = None


class DatasetSeries(BaseModel):
    """Daily values per product, aligned to `dates` (chart-ready, compact)."""

    dataset_id: str
    dates: list[str]
    items: list[ItemSeries]
