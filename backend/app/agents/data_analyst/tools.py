"""Tools for the chat assistant (Data Analyst).

A chat can have several files attached. Data tools take an optional `file`
(the attached file's name); it may be omitted when exactly one file is attached.

Most tools run fixed, parameterised pandas queries - the model only picks
parameters (validated by Pydantic). For anything those can't express,
`run_python` executes model-written pandas code in a throwaway, network-less
Docker container (see services/sandbox_service.py) with every attached file.
"""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from typing import Literal

import pandas as pd
from langchain_core.tools import BaseTool, StructuredTool
from pydantic import BaseModel, Field

from app.services import analysis_service, forecast_service, sandbox_service
from app.utils.time import today_local, tomorrow_local

NO_FILES = "No file is attached to this chat. Ask the owner to attach a sales file with the paperclip button."


class AnalystFile:
    def __init__(self, name: str, df: pd.DataFrame, units: dict[str, str], latest_plan: Callable[[], Awaitable[dict]]):
        self.name = name
        self.df = df
        self.units = units
        self.latest_plan = latest_plan


class AnalystContext:
    """The files attached to this chat, by display name."""

    def __init__(
        self,
        files: list[AnalystFile],
        purchase_lists: list | None = None,
        start_run: Callable[[str], Awaitable[dict]] | None = None,
        run_status: Callable[[str], Awaitable[dict]] | None = None,
    ):
        self.files = {f.name: f for f in files}
        self.images: list[str] = []  # base64 PNG charts produced this turn
        self.purchase_lists = purchase_lists or []
        self.start_run = start_run
        self.run_status = run_status
        self.runs: list[str] = []  # procurement runs started this turn

    def resolve(self, name: str | None) -> AnalystFile:
        if not self.files:
            raise ValueError(NO_FILES)
        if not name:
            if len(self.files) == 1:
                return next(iter(self.files.values()))
            raise ValueError(f"Several files are attached; pass `file` as one of: {', '.join(self.files)}")
        key = name.strip().lower()
        for fname, f in self.files.items():
            if fname.lower() == key:
                return f
        partial = [f for fname, f in self.files.items() if key in fname.lower()]
        if len(partial) == 1:
            return partial[0]
        raise ValueError(f"No attached file called '{name}'. Attached: {', '.join(self.files)}")


FileField = Field(None, description="Name of the attached file to use; omit if only one file is attached")


class FileArg(BaseModel):
    file: str | None = FileField


class SalesQuery(BaseModel):
    file: str | None = FileField
    item: str | None = Field(None, description="Product name; omit for all products")
    start_date: str | None = Field(None, description="Inclusive start, YYYY-MM-DD", pattern=r"^\d{4}-\d{2}-\d{2}$")
    end_date: str | None = Field(None, description="Inclusive end, YYYY-MM-DD", pattern=r"^\d{4}-\d{2}-\d{2}$")
    group_by: Literal["day", "week", "month", "weekday", "item"] = Field("item", description="How to group rows")
    metric: Literal["sum", "mean", "max", "min"] = Field("sum", description="Aggregation per group")
    field: Literal["sold", "wasted"] = Field("sold", description="Quantity sold, or quantity wasted")


class PythonCode(BaseModel):
    code: str = Field(
        min_length=1,
        max_length=8000,
        description="pandas/numpy/matplotlib code. `dfs` maps file name -> DataFrame; `df` is the first attached "
        "file. print() what you need or assign the answer to `result`. Figures left open are shown as charts.",
    )


class ProcurementArgs(BaseModel):
    purchase_list: str | None = Field(None, description="Attached purchase list's file name; omit if only one is attached")


class ForecastArgs(BaseModel):
    file: str | None = FileField
    items: list[str] | None = Field(None, description="Product names to forecast; omit for all products")
    start_date: str | None = Field(
        None, description="First day to forecast, YYYY-MM-DD; omit for tomorrow", pattern=r"^\d{4}-\d{2}-\d{2}$"
    )
    end_date: str | None = Field(
        None, description="Last day to forecast, YYYY-MM-DD; omit for a single day", pattern=r"^\d{4}-\d{2}-\d{2}$"
    )


MAX_FORECAST_DAYS = 31
MAX_DAILY_ROWS = 150
STALE_AFTER_DAYS = 7


class RunArgs(BaseModel):
    run_id: str | None = Field(None, description="Run id; omit for the latest run started in this chat")


def _dump(obj) -> str:
    return json.dumps(obj, default=str, separators=(",", ":"))


def build_tools(ctx: AnalystContext) -> list[BaseTool]:
    def guarded(fn: Callable[..., dict]) -> Callable[..., Awaitable[str]]:
        async def run(file: str | None = None, **kwargs) -> str:
            try:
                f = ctx.resolve(file)
                return _dump({"file": f.name, **fn(f, **kwargs)})
            except ValueError as exc:
                return _dump({"error": str(exc)})

        return run

    async def latest_plan(file: str | None = None) -> str:
        try:
            f = ctx.resolve(file)
        except ValueError as exc:
            return _dump({"error": str(exc)})
        return _dump({"file": f.name, **(await f.latest_plan())})

    async def run_python(code: str) -> str:
        if not ctx.files:
            return _dump({"ok": False, "error": NO_FILES})
        res = await sandbox_service.run_python(code, {name: f.df for name, f in ctx.files.items()})
        out = res.model_dump(exclude={"duration_s", "frame_csv", "images"})
        if res.images:
            ctx.images.extend(res.images)
            out["charts"] = f"{len(res.images)} chart(s) rendered - the owner sees them under your reply."
        return _dump(out)

    async def forecast(
        file: str | None = None,
        items: list[str] | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> str:
        try:
            f = ctx.resolve(file)
        except ValueError as exc:
            return _dump({"error": str(exc)})
        known = sorted(f.df["item"].unique().tolist())
        chosen: list[str] = []
        for q in items or []:
            key = q.strip().lower()
            hits = [k for k in known if k.lower() == key] or [k for k in known if key in k.lower()]
            if not hits:
                return _dump({"error": f"No product like '{q}' in {f.name}. Products: {known}"})
            chosen.extend(h for h in hits if h not in chosen)
        chosen = chosen or known

        last = f.df["date"].max().normalize()
        if start_date:
            start = pd.Timestamp(start_date)
        else:  # tomorrow, or the day after the data if the file already reaches tomorrow
            start = max(pd.Timestamp(tomorrow_local()), last + pd.Timedelta(days=1))
        end = pd.Timestamp(end_date) if end_date else start
        if end < start:
            return _dump({"error": "end_date is before start_date"})
        if start <= last:
            return _dump({
                "error": f"{f.name} already has actual sales up to {last:%Y-%m-%d}; use query_sales for those days "
                "and forecast only days after it."
            })
        if (end - start).days + 1 > MAX_FORECAST_DAYS:
            return _dump({"error": f"Forecast at most {MAX_FORECAST_DAYS} days at a time; narrow the range."})
        if (end - last).days > forecast_service.MAX_RANGE_HORIZON_DAYS:
            return _dump({
                "error": f"The data ends {last:%Y-%m-%d}; can't forecast more than "
                f"{forecast_service.MAX_RANGE_HORIZON_DAYS} days beyond it. Ask the owner for newer data."
            })

        res = await forecast_service.forecast_range(f.df, chosen, start, end)
        n_days = (end - start).days + 1
        products = []
        for item, rows in res["days"].items():
            entry = {
                "item": item,
                "unit": f.units.get(item),
                "total_expected": round(sum(r["expected"] for r in rows), 1),
                "total_p70": round(sum(r["p70"] for r in rows), 1),
            }
            if n_days == 1 and rows:
                entry.update({k: rows[0][k] for k in ("expected", "low", "high", "p70")})
            products.append(entry)
        products.sort(key=lambda e: e["total_expected"], reverse=True)
        days_since = (today_local() - last.date()).days
        out = {
            "file": f.name,
            "model": res["model"],
            "fallback_reason": res["fallback_reason"],
            "today": today_local().isoformat(),
            "last_date_in_data": f"{last:%Y-%m-%d}",
            "data_is_stale": days_since > STALE_AFTER_DAYS,
            "window": {"start": f"{start:%Y-%m-%d} ({start:%A})", "end": f"{end:%Y-%m-%d} ({end:%A})", "days": n_days},
            "products": products,
            "notes": "expected = median; low-high = 80% range; p70 = sensible 'prepare this much' level. "
            "Totals are sums of daily values.",
        }
        if n_days > 1:
            if n_days * len(res["days"]) <= MAX_DAILY_ROWS:
                out["daily"] = {
                    item: [{**r, "weekday": f"{pd.Timestamp(r['date']):%a}"} for r in rows]
                    for item, rows in res["days"].items()
                }
            else:
                out["daily"] = "omitted (too many rows) - call again with fewer products for day-by-day numbers"
        return _dump(out)

    def make(coro, name: str, description: str, schema: type[BaseModel]) -> BaseTool:
        return StructuredTool.from_function(coroutine=coro, name=name, description=description, args_schema=schema)

    async def start_procurement(purchase_list: str | None = None) -> str:
        if not ctx.purchase_lists or ctx.start_run is None:
            return _dump({"error": "No purchase list is attached. Ask the owner to attach one (CSV/Excel) with the paperclip."})
        lists = ctx.purchase_lists
        if purchase_list:
            lists = [p for p in lists if purchase_list.lower() in p.filename.lower()] or lists
        if len(lists) > 1 and not purchase_list:
            return _dump({"error": f"Several purchase lists attached; pass purchase_list as one of: {[p.filename for p in lists]}"})
        started = await ctx.start_run(lists[0].id)
        ctx.runs.append(started["run_id"])
        return _dump({**started, "note": "Running now in the background; the owner sees it live in the card under your reply."})

    async def procurement_status(run_id: str | None = None) -> str:
        rid = run_id or (ctx.runs[-1] if ctx.runs else None)
        if rid is None or ctx.run_status is None:
            return _dump({"error": "No run id given and none started in this turn."})
        try:
            return _dump(await ctx.run_status(rid))
        except Exception as exc:
            return _dump({"error": str(exc)})

    any_waste = any("wasted" in f.df.columns for f in ctx.files.values())
    procurement_tools = (
        [
            make(start_procurement, "start_procurement", "Start the procurement swarm for an attached purchase list: subagents get quotes from every seller's agent, then the cheapest mix is ordered automatically.", ProcurementArgs),
            make(procurement_status, "procurement_status", "Status, decision (what was bought where, totals, savings) and orders of a procurement run.", RunArgs),
        ]
        if ctx.start_run
        else []
    )
    return [*procurement_tools,
        make(
            guarded(lambda f: analysis_service.profile(f.df, f.units)),
            "dataset_overview",
            "Products, units, date range, and daily min/mean/max per product for one attached file.",
            FileArg,
        ),
        make(
            guarded(lambda f, **q: analysis_service.query(f.df, **q)),
            "query_sales",
            "Aggregate sold or wasted quantities in one attached file, filtered by product and date range, "
            "grouped by day/week/month/weekday/item.",
            SalesQuery,
        ),
        make(
            guarded(lambda f: analysis_service.trends(f.df)),
            "recent_trends",
            "Per product in one file: last 7 days vs previous 7 days, and average by weekday.",
            FileArg,
        ),
        make(
            guarded(lambda f: analysis_service.waste(f.df)),
            "waste_report",
            "Waste per product over the last 28 days for one file (if it has waste data).",
            FileArg,
        ),
        make(latest_plan, "latest_plan", "The most recent saved tomorrow-plan (forecast + recommendations) for one file.", FileArg),
        make(
            forecast,
            "forecast",
            "Forecast FUTURE demand with the TimesFM forecasting model for one attached file: chosen products "
            "(or all) for one day or a date range (max 31 days, only days after the file's last date). Returns "
            "expected (median), low-high (80% range) and p70 per product, daily values for ranges, and totals.",
            ForecastArgs,
        ),
        make(
            run_python,
            "run_python",
            "Run pandas/numpy code on ALL attached files in an isolated sandbox (no network, no disk, 20s limit). "
            "`dfs` = {file name: DataFrame}; `df` = the first file. Columns: date (datetime64), item (str), "
            "quantity (float, units sold)" + (", wasted (float) where available" if any_waste else "") + ". "
            "One row per product per day; missing days are 0. pd, np and plt (matplotlib, house style preset) are "
            "imported. print() or set `result`; any open matplotlib figure is shown to the owner as a chart. "
            "Use for charts, cross-file comparisons and anything the other tools can't express.",
            PythonCode,
        ),
    ]
