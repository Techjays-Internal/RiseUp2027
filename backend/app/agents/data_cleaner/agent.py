"""Data Cleaner: turns a messy upload into a validated, analysis-ready table.

Loop (LangGraph create_agent): inspect -> write pandas -> run in sandbox -> strict validation
-> fix and retry -> submit. Checkpointed as thread `clean:{dataset_id}` for an audit trail.
"""

from __future__ import annotations

import pandas as pd
from pydantic import BaseModel

from app.agents.common.builder import build_agent
from app.agents.common.checkpointer import cleaning_thread, thread_config
from app.agents.data_cleaner.prompts import SYSTEM_PROMPT, task_message
from app.agents.data_cleaner.tools import CleanerContext, StepLogger, build_tools
from app.utils import tabular
from app.utils.time import time_context

# inspect + a few column looks + up to ~6 cleaning attempts + submit.
RECURSION_LIMIT = 40


class CleaningOutcome(BaseModel):
    model_config = {"arbitrary_types_allowed": True}

    ok: bool
    data: tabular.LoadedData | None = None
    code: str | None = None
    summary: str | None = None
    actions: list[str] = []
    attempts: int = 0
    error: str | None = None


async def run(
    dataset_id: str, filename: str, raw_df: pd.DataFrame, raw_csv: str, issues: list[str], log_step: StepLogger
) -> CleaningOutcome:
    ctx = CleanerContext(raw_df, raw_csv, issues, log_step)
    agent = build_agent(build_tools(ctx), SYSTEM_PROMPT + "\n" + time_context(), persistent=True)
    thread = cleaning_thread(dataset_id)
    try:
        await agent.ainvoke(
            {"messages": [{"role": "user", "content": task_message(filename, issues)}]},
            config=thread_config(thread, RECURSION_LIMIT),
        )
    except Exception as exc:  # recursion limit, LLM gateway down, ...
        if ctx.last_valid is None:
            return CleaningOutcome(ok=False, attempts=ctx.attempts, error=f"{type(exc).__name__}: {exc}"[:500])

    if ctx.last_valid is None:
        return CleaningOutcome(ok=False, attempts=ctx.attempts, error="The cleaner couldn't produce a table that passes validation.")
    code, data = ctx.last_valid
    sub = ctx.submitted or {"summary": "The file was cleaned and validated.", "actions": []}
    return CleaningOutcome(
        ok=True, data=data, code=code, summary=sub["summary"], actions=sub["actions"], attempts=ctx.attempts
    )
