"""Tools for the Demand Planner agent.

Tools are built per job and closed over that job's dataset, so the model never
passes data around - it only decides which analysis to run. They are async so
progress can be written to MongoDB as each tool starts and finishes.
"""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable

import pandas as pd
from langchain_core.tools import BaseTool, tool

from app.schemas.forecast import ForecastResult
from app.schemas.job import StepKind
from app.services import analysis_service, forecast_service
from app.utils.time import today_local, tomorrow_local

StepLogger = Callable[[StepKind, str], Awaitable[None]]

MAX_HORIZON_DAYS = 120  # TimesFM service limit is 128
STALE_AFTER_DAYS = 7


class PlanDates:
    """Which date the plan is for, relative to the real calendar and the data.

    The plan is for the real tomorrow (business timezone). If the file ends earlier,
    the forecast looks `horizon` days ahead of the last data day to reach it.
    """

    def __init__(self, df: pd.DataFrame):
        self.today = today_local()
        self.last_data = df["date"].max().date()
        tomorrow = tomorrow_local()
        gap = (tomorrow - self.last_data).days
        if gap < 1:  # file already contains tomorrow (or later): plan for the day after the data
            self.horizon = 1
        else:
            self.horizon = min(gap, MAX_HORIZON_DAYS)
        self.target = self.last_data + pd.Timedelta(days=self.horizon).to_pytimedelta()
        self.days_since_data = (self.today - self.last_data).days

    @property
    def stale(self) -> bool:
        return self.days_since_data > STALE_AFTER_DAYS

    def as_dict(self) -> dict:
        return {
            "today": self.today.isoformat(),
            "plan_for": self.target.isoformat(),
            "plan_for_weekday": f"{self.target:%A}",
            "last_date_in_data": self.last_data.isoformat(),
            "days_since_last_data": self.days_since_data,
            "forecast_horizon_days": self.horizon,
            "data_is_stale": self.stale,
        }


class ToolContext:
    """Per-job state shared by the tools."""

    def __init__(self, df: pd.DataFrame, units: dict[str, str], log_step: StepLogger):
        self.df = df
        self.units = units
        self.log_step = log_step
        self.dates = PlanDates(df)
        self.forecast: ForecastResult | None = None

    async def ensure_forecast(self) -> ForecastResult:
        if self.forecast is None:
            self.forecast = await forecast_service.forecast(self.df, self.units, horizon=self.dates.horizon)
        return self.forecast


def _dump(obj) -> str:
    return json.dumps(obj, default=str, separators=(",", ":"))


def build_tools(ctx: ToolContext) -> list[BaseTool]:
    async def logged(name: str, fn: Callable[[], Awaitable[dict]]) -> str:
        await ctx.log_step("tool_start", name)
        try:
            result = await fn()
        except Exception as exc:
            await ctx.log_step("error", f"{name} failed: {exc}")
            return _dump({"error": str(exc)})
        await ctx.log_step("tool_end", f"{name} done")
        return _dump(result)

    async def _profile() -> dict:
        return {**analysis_service.profile(ctx.df, ctx.units), "dates": ctx.dates.as_dict()}

    async def _trends() -> dict:
        return analysis_service.trends(ctx.df, target=ctx.dates.target)

    async def _waste() -> dict:
        return analysis_service.waste(ctx.df)

    async def _forecast() -> dict:
        fc = await ctx.ensure_forecast()
        if fc.fallback_reason:
            await ctx.log_step("info", f"Using baseline forecaster ({fc.fallback_reason})")
        return {**fc.model_dump(), "dates": ctx.dates.as_dict()}

    @tool
    async def profile_data() -> str:
        """Profile the sales history: items, units, date range, daily min/mean/max per item, and the plan dates
        (today, the date the plan is for, last date in the data, whether the data is stale)."""
        return await logged("profile_data", _profile)

    @tool
    async def recent_trends() -> str:
        """Last 7 days of data vs the 7 before per item, average by weekday, and the weekday of the plan date."""
        return await logged("recent_trends", _trends)

    @tool
    async def forecast_tomorrow() -> str:
        """Forecast demand on the plan date (the real tomorrow) for every item with TimesFM.
        Returns low (p10), expected (median), p70 and high (p90), plus the plan dates."""
        return await logged("forecast_tomorrow", _forecast)

    @tool
    async def waste_report() -> str:
        """Waste over the last 28 days per item (only if the file has a wasted/leftover column)."""
        return await logged("waste_report", _waste)

    return [profile_data, recent_trends, forecast_tomorrow, waste_report]
