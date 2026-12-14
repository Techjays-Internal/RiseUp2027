"""investigate(period) -> InvestigationReport. The one engine every entry point calls."""
from __future__ import annotations

import os
import pathlib
from typing import Any, Callable

from agent.loop import MAX_STEPS, RunResult, run_agent
from agent.prompts import SYSTEM_PROMPT, user_message
from agent.schemas import InvestigationReport, Period, ReportBody, Verdict
from agent.actions import PendingActions
from agent.memory import CampaignMemory
from agent.policy import Policy, apply_policy
from agent.store import LogStore
from agent.tools import ToolBox
from agent.trace import Trace

DEFAULT_MODEL = "anthropic/claude-haiku-5-5"


ENGINES = ("pydantic_ai", "raw")
DEFAULT_ENGINE = "pydantic_ai"


def investigate(period: Period, store: LogStore, *, model: Any = None, trace: Trace | None = None,
                max_steps: int = MAX_STEPS, engine: str = DEFAULT_ENGINE,
                complete: Callable[..., Any] | None = None, memory: CampaignMemory | None = None,
                max_cost: float | None = None, policy: Policy | None = None, actions: PendingActions | None = None) -> tuple[InvestigationReport, RunResult, Trace]:
    """engine='pydantic_ai' (default) or 'raw' (hand-written loop, kept as fallback and baseline).
    `complete` is the raw loop's injectable model call; `model` may be a Pydantic AI model object."""
    if engine not in ENGINES:
        raise ValueError(f"engine must be one of {ENGINES}")
    model = model or os.environ.get("SHERLOG_MODEL", DEFAULT_MODEL)
    trace = trace or Trace()
    policy = policy or Policy.load()
    user = user_message(period.start, period.end, policy.entries)
    if engine == "pydantic_ai":
        from agent.pai_engine import run_pydantic_ai
        res = run_pydantic_ai(period, store, model, trace, max_steps=max_steps, max_cost=max_cost, user=user)
    else:
        toolbox = ToolBox(store, period.start, period.end)

        def known(ids: list[str]) -> set[str]:
            ph = ",".join("?" * len(ids))
            return {r[0] for r in store.rows(f"SELECT request_id FROM requests WHERE request_id IN ({ph})", ids)}

        res = run_agent(SYSTEM_PROMPT, user, toolbox, model, trace, known_request_ids=known,
                        max_steps=max_steps, complete=complete, max_cost=max_cost)
    body = res.report or ReportBody(
        verdict=Verdict.unclear,
        summary=f"Investigation did not produce a report (stopped: {res.stop_reason}).")
    report = InvestigationReport(**body.model_dump(), period=period,
                                 incomplete=res.incomplete or res.report is None)
    # The model proposes; code decides. Policy first, then filing for a human. Neither can be talked out of by log text.
    for w in policy.warnings:
        trace.log("error", error=f"policy: {w}")
    report.recommended_actions, report.rejected_actions = apply_policy(report.recommended_actions, policy)
    for r in report.rejected_actions:
        trace.log("action_rejected", target=r.action.target, action_type=r.action.type.value, reason=r.reason)
    if actions is not None:
        try:
            report.pending_action_ids = [actions.propose(a, period)["id"] for a in report.recommended_actions]
        except Exception as e:   # filing is a convenience for the human: failing must not lose the report
            trace.log("error", error=f"pending actions: {type(e).__name__}: {str(e)[:200]}")
    if memory is not None and report.campaigns:
        try:
            report.recurring = memory.observe(report)
        except Exception as e:   # memory is a label on the report: a failure here must never lose the report
            trace.log("error", error=f"campaign memory: {type(e).__name__}: {str(e)[:200]}")
    return report, res, trace


def render_markdown(r: InvestigationReport, run: RunResult | None = None) -> str:
    L = [f"# Sherlog investigation: {r.period.start:%Y-%m-%d %H:%M} to {r.period.end:%Y-%m-%d %H:%M} UTC", "",
         f"**Verdict:** {r.verdict.value}" + ("  (incomplete)" if r.incomplete else ""), "", r.summary, ""]
    if r.attack_types:
        L += ["## Attack types", *[f"- {a}" for a in r.attack_types], ""]
    if r.campaigns:
        L += ["## Campaigns"]
        for i, c in enumerate(r.campaigns, 1):
            L += [f"### {i}. {c.technique}",
                  f"- Sources: {', '.join(c.source_ips)}",
                  f"- Targets: {', '.join(c.target_paths[:5])}",
                  f"- Seen: {c.first_seen.isoformat()} to {c.last_seen.isoformat()} ({c.request_count} requests)",
                  f"- Evidence: {', '.join(c.evidence[:8])}"]
            for rc in (x for x in r.recurring if x.campaign_index == i - 1):
                L.append(f"- **Seen before** as {rc.memory_id}: first seen {rc.first_seen_overall:%Y-%m-%d %H:%M}, "
                         f"{rc.windows_seen_before} earlier window(s), latest ended {rc.last_window_end:%Y-%m-%d %H:%M}")
            L.append("")
    if r.recommended_actions:
        L += ["## Proposed actions (need human approval)"]
        if r.pending_action_ids:
            L += [f"Filed as {', '.join(r.pending_action_ids)}. Review with `sherlog actions list`.", ""]
        L += [f"- {a.type.value} `{a.target}` for {a.ttl_hours}h (confidence {a.confidence:.2f}): {a.rationale}"
              for a in r.recommended_actions] + [""]
    if r.rejected_actions:
        L += ["## Proposals refused by policy"]
        L += [f"- {x.action.type.value} `{x.action.target}`: {x.reason}" for x in r.rejected_actions] + [""]
    if run:
        cost = f"${run.cost_usd:.4f}" if run.cost_usd is not None else "n/a"
        L += ["---", f"Run: {run.steps} steps, {run.input_tokens + run.output_tokens} tokens, cost {cost}, "
                     f"{run.latency_ms / 1000:.1f}s model time."]
    return "\n".join(L) + "\n"


def write_report(r: InvestigationReport, run: RunResult | None, out_dir: pathlib.Path) -> tuple[pathlib.Path, pathlib.Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{r.period.start:%Y%m%dT%H%M}_{r.period.end:%Y%m%dT%H%M}"
    md, js = out_dir / f"{stem}.md", out_dir / f"{stem}.json"
    md.write_text(render_markdown(r, run))
    js.write_text(r.model_dump_json(indent=2))
    return md, js
