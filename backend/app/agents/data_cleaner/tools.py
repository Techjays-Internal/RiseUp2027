"""Tools for the Data Cleaner agent.

The agent writes pandas cleaning code; it runs in the network-less sandbox
against the raw upload; the output is checked by the strict, deterministic
validator (utils/quality.validate_clean). Only a validated table can be submitted.
"""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable

import pandas as pd
from langchain_core.tools import BaseTool, StructuredTool
from pydantic import BaseModel, Field

from app.services import sandbox_service
from app.utils import quality, tabular

StepLogger = Callable[[str, str], Awaitable[None]]
MAX_SAMPLE = 8


class CleanerContext:
    def __init__(self, raw_df: pd.DataFrame, raw_csv: str, issues: list[str], log_step: StepLogger):
        self.raw_df = raw_df
        self.raw_csv = raw_csv
        self.issues = issues
        self.log_step = log_step
        self.attempts = 0
        self.last_valid: tuple[str, tabular.LoadedData] | None = None  # (code, data)
        self.submitted: dict | None = None


class ColumnArg(BaseModel):
    column: str = Field(description="Exact column name from inspect_data")
    limit: int = Field(40, ge=1, le=200)


class CleaningCode(BaseModel):
    code: str = Field(min_length=1, max_length=8000, description="pandas code that reads `raw` and assigns `clean`")


class Submission(BaseModel):
    summary: str = Field(min_length=5, max_length=600)
    actions: list[str] = Field(min_length=1, max_length=20)


class _NoArgs(BaseModel):
    pass


def _dump(obj) -> str:
    return json.dumps(obj, default=str, separators=(",", ":"))


def _column_report(s: pd.Series) -> dict:
    text = s.astype(str).str.strip()
    nullish = s.isna() | text.str.lower().isin(quality.NULL_TOKENS)
    non_null = text[~nullish]
    nums = pd.to_numeric(non_null.str.replace(",", "", regex=False), errors="coerce")
    dates = pd.to_datetime(non_null, errors="coerce", format="mixed")
    return {
        "nulls": int(nullish.sum()),
        "unique": int(non_null.nunique()),
        "numeric_rate": round(float(nums.notna().mean()), 3) if len(non_null) else 0,
        "date_rate": round(float(dates.notna().mean()), 3) if len(non_null) else 0,
        "top_values": non_null.value_counts().head(MAX_SAMPLE).to_dict(),
    }


def build_tools(ctx: CleanerContext) -> list[BaseTool]:
    async def inspect_data() -> str:
        df = ctx.raw_df
        return _dump(
            {
                "rows": len(df),
                "columns": {c: _column_report(df[c]) for c in df.columns[:40]},
                "first_rows": df.head(10).to_dict("records"),
                "issues_found": ctx.issues,
            }
        )

    async def column_values(column: str, limit: int = 40) -> str:
        if column not in ctx.raw_df.columns:
            return _dump({"error": f"No column '{column}'. Columns: {list(ctx.raw_df.columns)}"})
        counts = ctx.raw_df[column].fillna("<empty>").value_counts().head(limit)
        return _dump({"column": column, "distinct": int(ctx.raw_df[column].nunique()), "values": counts.to_dict()})

    async def run_cleaning(code: str) -> str:
        ctx.attempts += 1
        await ctx.log_step("tool_start", f"Trying cleaning code (attempt {ctx.attempts})")
        res = await sandbox_service.run_cleaning(code, ctx.raw_csv)
        if not res.ok or res.frame_csv is None:
            await ctx.log_step("error", "Code failed - the agent will fix it")
            return _dump({"valid": False, "stage": "code", "error": res.error, "stdout": res.stdout[-1500:]})
        loaded, errors = quality.validate_clean(res.frame_csv)
        if errors:
            await ctx.log_step("info", f"Validation found {len(errors)} problem(s) - fixing")
            return _dump({"valid": False, "stage": "validation", "errors": errors, "stdout": res.stdout[-1500:]})
        ctx.last_valid = (code, loaded)
        df = loaded.df
        await ctx.log_step("tool_end", f"Clean table passed validation ({len(df):,} rows)")
        return _dump(
            {
                "valid": True,
                "rows": len(df),
                "days": int(df["date"].nunique()),
                "date_range": [df["date"].min().strftime("%Y-%m-%d"), df["date"].max().strftime("%Y-%m-%d")],
                "items": sorted(df["item"].unique().tolist())[:40],
                "has_wasted": "wasted" in df.columns,
                "units": loaded.units,
                "preview": tabular.to_records(df.head(6)),
                "stdout": res.stdout[-800:],
            }
        )

    async def submit_cleaning(summary: str, actions: list[str]) -> str:
        if ctx.last_valid is None:
            return _dump({"accepted": False, "error": "No validated table yet. Run `run_cleaning` until it passes."})
        ctx.submitted = {"summary": summary, "actions": actions}
        return _dump({"accepted": True})

    def make(fn, name, desc, schema):
        return StructuredTool.from_function(coroutine=fn, name=name, description=desc, args_schema=schema)

    return [
        make(inspect_data, "inspect_data", "Columns, null counts, value samples, parse rates, first rows, issues found.", _NoArgs),
        make(column_values, "column_values", "Value counts for one raw column.", ColumnArg),
        make(
            run_cleaning,
            "run_cleaning",
            "Run pandas cleaning code in the sandbox (`raw` = upload as text; assign `clean`). Returns strict validation.",
            CleaningCode,
        ),
        make(submit_cleaning, "submit_cleaning", "Submit the last validated table with a summary and actions.", Submission),
    ]
