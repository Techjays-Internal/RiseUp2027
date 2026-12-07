"""Harness guards - the rules OUR code enforces around the model (week 2, Phase 2).

The model decides what to do next; these guards decide whether it is ALLOWED to, and
when the run must stop. They are plain functions over the graph state, so they are easy
to test without calling Claude (see scripts/test_guards.py).

  budget       per-run caps on steps and estimated cost; a soft warning before the cap
  loop         the same tool with the same arguments again -> refused, not re-run
  breaker      a tool that fails N times in a row (timeouts, network) is switched off
  partial      when the run stops early, whatever was gathered is still saved as a report
"""

import json
import re
from datetime import datetime

from research_agent.tools import report as report_tool
from research_agent.tools.errors import tool_error

# --- 1. Budgets --------------------------------------------------------------------------
WARN_AT = 0.7  # warn the model when 70% of the step or cost budget is used


def budget_exceeded(step: int, cost: float, repeats: int, *, max_steps: int, max_cost: float,
                    max_repeats: int, next_call_cost: float = 0.0, context_tokens: int = 0,
                    max_context_tokens: int = 0) -> str | None:
    """Return why the run must stop now, or None to continue.

    The cost check looks AHEAD: the conversation only grows, so the next model call costs at
    least as much as the last one. Checking only `cost >= max_cost` let a run with a $0.05 cap
    spend $0.117 (measured) - each call can overshoot, plus the wrap-up call on top. Stopping
    when `cost + next_call_cost` reaches the cap leaves room for the wrap-up call itself.
    """
    if step >= max_steps:
        return "max_steps"
    if max_cost > 0 and cost + next_call_cost >= max_cost:
        return "max_cost"
    if repeats >= max_repeats:
        return "loop_detected"
    # Context guard: the conversation is only ever APPENDED to (editing old messages would break
    # the prompt cache and, on Sonnet/Opus 5.5, invalidate the model's earlier reasoning). So a
    # run that has read too much is wrapped up instead of trimmed.
    if max_context_tokens > 0 and context_tokens >= max_context_tokens:
        return "context_full"
    return None


def budget_warning(step: int, cost: float, *, max_steps: int, max_cost: float) -> str | None:
    """A message for the model when it is close to a cap (sent once)."""
    near_steps = step >= max_steps * WARN_AT
    near_cost = max_cost > 0 and cost >= max_cost * WARN_AT
    if not (near_steps or near_cost):
        return None
    return (f"Budget almost used: step {step}/{max_steps}, estimated cost ${cost:.2f}/${max_cost:.2f}. "
            "Stop exploring. Read at most one or two more pages if essential, then call write_report.")


# --- 2. Loop detection -------------------------------------------------------------------
REPEATED = "repeated_call"


def call_signature(tool: str, args: dict) -> str:
    """Normalise arguments so trivially different calls count as the same call."""
    norm = {}
    for k, v in sorted(args.items()):
        if isinstance(v, str):
            v = re.sub(r"\s+", " ", v.strip().lower())
            if k == "url":
                v = v.rstrip("/").removeprefix("http://").removeprefix("https://").removeprefix("www.")
        norm[k] = v
    return f"{tool}:{json.dumps(norm, sort_keys=True, default=str)}"


def repeated_call_error(tool: str, first_step: int) -> dict:
    return tool_error(REPEATED, f"You already called {tool} with these exact arguments at step {first_step}. "
                      "It was not run again.",
                      "Use the earlier result, or change the query/URL. If you have enough, call write_report.")


# --- 3. Circuit breaker ------------------------------------------------------------------
BREAKER_LIMIT = 3  # consecutive infrastructure failures before a tool is switched off
TOOL_DOWN = "tool_unavailable"
_INFRA_ERRORS = {"timeout", "network", "rate_limited", "internal_error"}  # not "the page is 404"


def update_fail_streak(streak: dict[str, int], tool: str, result: dict) -> dict[str, int]:
    """Consecutive infrastructure failures per tool. Any other outcome resets the count."""
    streak = dict(streak)
    streak[tool] = streak.get(tool, 0) + 1 if result.get("error_type") in _INFRA_ERRORS else 0
    return streak


def breaker_open(streak: dict[str, int], tool: str) -> bool:
    return streak.get(tool, 0) >= BREAKER_LIMIT


def tool_down_error(tool: str) -> dict:
    return tool_error(TOOL_DOWN, f"{tool} failed {BREAKER_LIMIT} times in a row (timeouts/network errors), "
                      "so it is switched off for the rest of this run.",
                      f"Do not call {tool} again. Use the other tools or the pages you already read; if you "
                      "cannot verify the answer, call write_report and say 'insufficient evidence'.")


# --- 4. Partial report (the research is never thrown away) -------------------------------
STOP_EXPLANATIONS = {
    "max_steps": "the step limit was reached",
    "max_cost": "the cost limit for one run was reached",
    "loop_detected": "the agent kept repeating the same tool calls",
    "no_report_after_nudges": "the agent did not submit a report when asked",
    "max_tokens": "the model's reply was cut off (output token limit)",
    "context_full": "the conversation grew too long (context limit for one run)",
}


def wrap_up_message(reason: str) -> str:
    why = STOP_EXPLANATIONS.get(reason, reason)
    return (f"STOP: the run is ending because {why}. Do not search or fetch anything more. "
            "Call write_report NOW using only pages you already read. Begin the report with "
            f"'**Partial report** - research stopped early ({why}).' and say 'insufficient evidence' "
            "for anything you could not verify.")


def write_partial_report(question: str, reason: str, pages: list[dict], notes: str = "") -> str:
    """Last resort, written by code (no model call): list what was gathered so nothing is lost."""
    why = STOP_EXPLANATIONS.get(reason, reason)
    lines = [f"# Partial research notes: {question}", "",
             f"**Partial report** - research stopped early ({why}) before a final report was written. "
             "This is insufficient evidence for a final answer; the pages below were read and may help.", ""]
    if notes.strip():
        lines += ["## Last notes from the agent", "", notes.strip()[:2000], ""]
    lines += ["## Pages read", ""]
    lines += [f"{i}. [{p.get('title') or p['url']}]({p['url']})" for i, p in enumerate(pages, 1)] or \
             ["_No pages were read._"]
    report_tool.OUTPUT_DIR.mkdir(exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", question.lower()).strip("-")[:40] or "report"
    path = report_tool.OUTPUT_DIR / f"{datetime.now():%Y%m%d-%H%M%S}-partial-{slug}.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(path)

