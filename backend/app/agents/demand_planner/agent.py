"""Demand Planner: forecasts tomorrow and recommends quantities (runs as a background job).

Memory:
- Each run is a LangGraph thread (`plan:{job_id}`) checkpointed in MongoDB - an auditable record of
  every tool call and the model's reasoning for that plan.
- Long-term: business profile + memories in the system prompt (read-only here; the chat agents write them).
"""

from __future__ import annotations

import logging

import pandas as pd
from beanie import PydanticObjectId
from pydantic import BaseModel

from app.agents.common.builder import build_agent, business_context, last_turn
from app.agents.common.checkpointer import plan_thread, thread_config
from app.agents.demand_planner.output_parser import parse_report
from app.agents.demand_planner.prompts import SYSTEM_PROMPT, user_message
from app.agents.demand_planner.tools import StepLogger, ToolContext, build_tools
from app.schemas.agent import AgentReport
from app.schemas.forecast import ForecastResult
from app.services import business_service

log = logging.getLogger(__name__)

# 4 tools + final answer, with headroom. Each model call is one SubAPI CLI run.
RECURSION_LIMIT = 14


class AgentOutcome(BaseModel):
    report: AgentReport | None
    forecast: ForecastResult
    raw_answer: str
    parse_error: str | None = None


def _merge_units(df: pd.DataFrame, units: dict[str, str], profile: dict | None) -> dict[str, str]:
    """Units from the file win; units from the business profile fill gaps (case-insensitive)."""
    profile_units = {i["name"].lower(): i["unit"] for i in (profile or {}).get("items", []) if i.get("unit")}
    from_profile = {item: profile_units[item.lower()] for item in df["item"].unique() if item.lower() in profile_units}
    return {**from_profile, **units}


async def run(
    user_id: PydanticObjectId,
    job_id: str,
    df: pd.DataFrame,
    units: dict[str, str],
    notes: str | None,
    log_step: StepLogger,
) -> AgentOutcome:
    profile = await business_service.get_agent_context(user_id)
    ctx = ToolContext(df, _merge_units(df, units, profile), log_step)
    agent = build_agent(build_tools(ctx), SYSTEM_PROMPT + await business_context(user_id), persistent=True)

    who = f" for {profile['owner_name']}" if profile and profile.get("owner_name") else ""
    d = ctx.dates
    await log_step("info", f"Demand Planner started{who}: planning for {d.target:%a %d %b}")
    if d.stale:
        await log_step("info", f"Newest data is from {d.last_data:%d %b} ({d.days_since_data} days ago)")
    thread = plan_thread(job_id)
    state = await agent.ainvoke(
        {"messages": [{"role": "user", "content": user_message(notes)}]},
        config=thread_config(thread, RECURSION_LIMIT),
    )
    raw, _ = last_turn(state["messages"])
    raw = raw or ""

    # The forecast table is always shown, even if the model skipped the tool.
    forecast = await ctx.ensure_forecast()
    report, parse_error = parse_report(raw)
    if parse_error:
        await log_step("error", parse_error)
    elif report.target_date != forecast.target_date:
        # Guardrail: the plan date comes from the calendar, not from the model.
        report = report.model_copy(update={"target_date": forecast.target_date})
    return AgentOutcome(report=report, forecast=forecast, raw_answer=raw, parse_error=parse_error)
