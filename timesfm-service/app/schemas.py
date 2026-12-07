from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.config import settings

QUANTILE_KEYS = ["p10", "p20", "p30", "p40", "p50", "p60", "p70", "p80", "p90"]


class ForecastRequest(BaseModel):
    horizon: int = Field(1, ge=1, le=settings.max_horizon, description="Steps to forecast after the last value")
    series: dict[str, list[float]] = Field(
        ...,
        min_length=1,
        max_length=settings.max_series,
        description="Named series, oldest value first, e.g. {'Milk': [21.5, 22, ...]}",
        examples=[{"Milk": [20, 22, 21, 25, 30, 31, 19, 21, 23, 22, 26, 29, 32, 20]}],
    )

    @field_validator("series")
    @classmethod
    def _min_length(cls, v: dict[str, list[float]]) -> dict[str, list[float]]:
        short = [name for name, values in v.items() if len(values) < 3]
        if short:
            raise ValueError(f"Each series needs at least 3 values; too short: {', '.join(short[:5])}")
        return v


class SeriesForecast(BaseModel):
    mean: list[float] = Field(description="Mean forecast per step")
    quantiles: dict[str, list[float]] = Field(description="p10..p90 per step; p50 is the median")


class ForecastResponse(BaseModel):
    model: str
    horizon: int
    forecasts: dict[str, SeriesForecast]


class Health(BaseModel):
    status: Literal["loading", "ready", "error"]
    model: str
    error: str | None = None
