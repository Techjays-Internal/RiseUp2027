from pydantic import BaseModel, Field


class ItemForecast(BaseModel):
    item: str
    unit: str | None = None
    date: str
    expected: float = Field(description="Point forecast (median)")
    low: float = Field(description="10th percentile")
    high: float = Field(description="90th percentile")
    p70: float = Field(description="70th percentile, a sensible 'prepare this much' level")
    last_7_day_avg: float


class ForecastResult(BaseModel):
    model: str
    fallback_reason: str | None = None
    target_date: str
    items: list[ItemForecast]
