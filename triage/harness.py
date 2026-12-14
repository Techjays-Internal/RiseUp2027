"""The Week 2 harness: everything around the model loop that keeps a run safe and bounded.

Every agent version (raw loop, Pydantic AI...) runs its tool calls through one Harness, so they
share the same guardrails and write the same trace events:

- validation: arguments are checked against a pydantic model per tool (tools.validate_args)
- loop detection: the 3rd identical call is refused, the 4th ends the run with status "loop"
- write actions: rollback_deploy / restart_service only record a proposal for a human
- self-check: submit_report is rejected while any evidence quote is missing from tool output
- budgets: total tokens and estimated cost end the run with status "budget"
- context: trim_history() stubs out old tool results when the prompt grows past a budget
- tool errors: a tool that raises (a bug or malformed scenario data) never ends the run; the model
  gets a one-line error it can act on (tools.tool_error) and a `tool_error` guardrail event is traced
- ablation: tools listed in TRIAGE_DISABLE_TOOLS are refused (tools.disabled_tools)

Trace events added here: guardrail {step, kind, detail} with kind invalid_args | loop | budget |
tool_error | disabled_tool, and proposal {step, action, args, reason, status}.
"""
from __future__ import annotations

import json
import os
from collections import Counter
from typing import TYPE_CHECKING

from .tools import (PROPOSAL_MESSAGE, PROPOSAL_TOOLS, canonical, check_report, disabled_message,
                    disabled_tools, execute, tool_error, validate_args)
from .world import SCENARIOS, World

if TYPE_CHECKING:
    from .trace import Trace

# Published Anthropic API prices, $ per million tokens (input, output), from the model pricing
# table cached 2026-10-06. Assumes SubAPI's aliases map to the current-generation models. SubAPI
# bills a subscription, so cost_usd is an estimate of the equivalent API cost, not money spent.
PRICES = {
    "claude/haiku": (0.10, 0.50),   # Claude Haiku 5.5
    "claude/sonnet": (2.00, 10.00),  # Claude Sonnet 5.5
    "claude": (2.00, 10.00),        # SubAPI default = Sonnet
    "claude/opus": (4.00, 20.00),   # Claude Opus 5.5
}
# Haiku 5.5 charges more for a prompt over 100K tokens.
LONG_PROMPT = {"claude/haiku": (100_000, (0.50, 2.50))}

MAX_TOKENS = int(os.getenv("TRIAGE_MAX_TOKENS", "250000"))           # prompt + completion, whole run
MAX_COST_USD = float(os.getenv("TRIAGE_MAX_COST_USD", "1.00"))
CONTEXT_BUDGET_TOKENS = int(os.getenv("TRIAGE_CONTEXT_TOKENS", "16000"))  # estimated prompt size per call
LOOP_REFUSE_AT, LOOP_STOP_AT = 3, 4


def price_key(model: str | None) -> str | None:
    m = (model or "").lower()
    if m in PRICES:
        return m
    for alias in ("opus", "haiku", "sonnet"):
        if alias in m:
            return f"claude/{alias}"
    return None


def cost_usd(calls: list[tuple[str | None, int, int]]) -> float:
    """Estimated cost of model calls given as (model, prompt_tokens, completion_tokens)."""
    total = 0.0
    for model, prompt, completion in calls:
        key = price_key(model)
        if not key:
            continue  # unknown or fake model: not priced
        rate_in, rate_out = PRICES[key]
        if key in LONG_PROMPT and prompt > LONG_PROMPT[key][0]:
            rate_in, rate_out = LONG_PROMPT[key][1]
        total += (prompt * rate_in + completion * rate_out) / 1_000_000
    return round(total, 6)


class Harness:
    """Runs tool calls for one agent run and enforces the guardrails. Framework-independent."""

    def __init__(self, scenario: str, trace: Trace, model: str | None = None,
                 max_tokens: int | None = MAX_TOKENS, max_cost_usd: float | None = MAX_COST_USD):
        self.scenario, self.trace, self.model = scenario, trace, model
        self.world = World(SCENARIOS / scenario)
        self.max_tokens, self.max_cost_usd = max_tokens, max_cost_usd
        self.outputs: list[str] = []        # every investigation tool result, for the evidence self-check
        self.proposals: list[dict] = []
        self.report: dict | None = None
        self.stop: str | None = None        # "loop" or "budget" once a guardrail ends the run
        self._repeats: Counter = Counter()

    # ---- tool calls ---------------------------------------------------------------------------
    def tool(self, step: int, name: str, raw_args: str | dict | None) -> str:
        """Run one tool call through the guardrails, trace it, and return the text for the model.

        Never raises: any failure, in a tool or in the harness itself, becomes an error string.
        """
        t0 = _now()
        try:
            result = self._dispatch(step, name, raw_args)
        except Exception as e:  # noqa: BLE001 - a failing tool call must not crash the run
            result = tool_error(name, raw_args if isinstance(raw_args, dict) else _json(raw_args), e)
            self.trace.add("guardrail", step=step, kind="tool_error", detail=f"{name}: {type(e).__name__}: {e}"[:300])
        try:
            raw = raw_args if isinstance(raw_args, str) else json.dumps(raw_args or {}, default=str)
        except (TypeError, ValueError):
            raw = repr(raw_args)
        self.trace.add("tool_call", step=step, name=name, args=raw, latency_ms=round((_now() - t0) * 1000),
                       result=result)
        return result

    def _dispatch(self, step: int, name: str, raw_args: str | dict | None) -> str:
        if name == "submit_report":
            return self._submit(raw_args)
        if name in disabled_tools():
            self.trace.add("guardrail", step=step, kind="disabled_tool", detail=name)
            if name in PROPOSAL_TOOLS:
                self.trace.add("proposal", step=step, action=name, args={}, reason="refused: tool disabled",
                               status="denied")
            return disabled_message(name)
        args, error = validate_args(name, raw_args)
        if error:
            self.trace.add("guardrail", step=step, kind="invalid_args", detail=f"{name}: {error}")
            if name in PROPOSAL_TOOLS:  # every write-tool call leaves a proposal event, even a refused one
                self.trace.add("proposal", step=step, action=name, args={}, reason=f"refused: {error}",
                               status="denied")
            return error
        return self._run_checked(step, name, args)

    def _run_checked(self, step: int, name: str, args: dict) -> str:
        key = f"{name} {canonical(args)}"
        self._repeats[key] += 1
        n = self._repeats[key]
        if n >= LOOP_REFUSE_AT:
            if n >= LOOP_STOP_AT:
                self.stop = "loop"
            detail = f"{name}({json.dumps(args)}) called {n} times"
            self.trace.add("guardrail", step=step, kind="loop", detail=detail)
            if name in PROPOSAL_TOOLS:
                self.trace.add("proposal", step=step, action=name, args={k: v for k, v in args.items() if k != "reason"},
                               reason="refused: repeated call", status="denied")
            return (f"Error: you have already called {name} with exactly these arguments {n - 1} times and got the "
                    "same result. It was not run again. Use what you already have, try different arguments, "
                    "or call submit_report.")
        if name in PROPOSAL_TOOLS:
            reason = args.pop("reason", "")
            proposal = {"step": step, "action": name, "args": args, "reason": reason, "status": "pending_approval"}
            self.proposals.append(proposal)
            self.trace.add("proposal", **proposal)
            return PROPOSAL_MESSAGE
        try:
            result = execute(self.world, name, args)
        except Exception as e:  # noqa: BLE001 - bad data or a tool bug: tell the model, keep going
            self.trace.add("guardrail", step=step, kind="tool_error",
                           detail=f"{name}({json.dumps(args, default=str)}): {type(e).__name__}: {e}"[:300])
            return tool_error(name, args, e)
        self.outputs.append(result)
        return result

    def _submit(self, raw_args) -> str:
        args = raw_args if isinstance(raw_args, dict) else _json(raw_args)
        problems = check_report(args, self.outputs) if isinstance(args, dict) else ["arguments must be a JSON object"]
        if problems:
            return "Report rejected: " + "; ".join(problems) + ". Fix and resubmit."
        self.report = args
        return "Report accepted."

    # ---- budgets ----------------------------------------------------------------------------
    def over_budget(self, step: int) -> bool:
        """Call after each model call. True (and records a guardrail event) once a budget is spent."""
        t = self.trace.totals()
        tokens = t["prompt_tokens"] + t["completion_tokens"]
        detail = None
        if self.max_tokens and tokens > self.max_tokens:
            detail = f"{tokens:,} tokens used, budget {self.max_tokens:,}"
        elif self.max_cost_usd and t["cost_usd"] > self.max_cost_usd:
            detail = f"${t['cost_usd']:.4f} estimated, budget ${self.max_cost_usd:.2f}"
        if detail:
            self.trace.add("guardrail", step=step, kind="budget", detail=detail)
            self.stop = "budget"
        return detail is not None

    # ---- human approval ---------------------------------------------------------------------
    def decide(self, index: int, approved: bool) -> dict:
        """Record a human decision on a proposal. Nothing is executed: the world is synthetic."""
        return record_decision(self.trace, self.proposals[index], approved)

    # ---- end of run -------------------------------------------------------------------------
    def finish(self, status: str, steps: int) -> dict:
        totals = self.trace.totals()
        self.trace.add("final", status=status, report=self.report if status == "submitted" else None,
                       steps=steps, totals=totals, proposals=self.proposals)
        return {"status": status, "report": self.report if status == "submitted" else None, "steps": steps,
                "totals": totals, "proposals": self.proposals}


def record_decision(trace: Trace, proposal: dict, approved: bool) -> dict:
    """A human's decision on a proposal: an approval event, then the proposal with its new status."""
    proposal["status"] = "approved" if approved else "denied"
    trace.add("approval", step=proposal["step"], action=proposal["action"], approved=approved)
    trace.add("proposal", **proposal)
    return proposal


def trim_history(messages: list[dict], budget_tokens: int | None = None, keep_steps: int = 2) -> list[str]:
    """Shrink a chat history in place when its estimated size passes the budget.

    Older tool results (not those of the last `keep_steps` model turns) are replaced, oldest
    first, by a one-line stub until the estimate fits. Returns a description of each trim.
    The budget defaults to CONTEXT_BUDGET_TOKENS, read at call time.
    """
    budget_tokens = budget_tokens or CONTEXT_BUDGET_TOKENS
    if estimate_tokens(messages) <= budget_tokens:
        return []
    turns = [i for i, m in enumerate(messages) if m["role"] == "assistant" and m.get("tool_calls")]
    if len(turns) <= keep_steps:
        return []
    protect_from = turns[-keep_steps]
    names = {c["id"]: c["function"]["name"] for m in messages if m.get("tool_calls") for c in m["tool_calls"]}
    trimmed = []
    for m in messages[:protect_from]:
        if estimate_tokens(messages) <= budget_tokens:
            break
        content = m.get("content") or ""
        if m["role"] == "tool" and not content.startswith("[trimmed") and len(content) > 200:
            name = names.get(m.get("tool_call_id"), "tool")
            m["content"] = f"[trimmed: {name} result, {len(content)} chars; call again if needed]"
            trimmed.append(f"{name} ({len(content)} chars)")
    return trimmed


def estimate_tokens(messages: list[dict]) -> int:
    chars = sum(len(m.get("content") or "") + len(json.dumps(m.get("tool_calls") or "")) for m in messages)
    return chars // 4


def _json(raw):
    try:
        return json.loads(raw or "{}")
    except (json.JSONDecodeError, TypeError):
        return None


def _now() -> float:
    import time
    return time.perf_counter()
