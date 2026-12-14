"""WarrantyLens agent: PydanticAI over an OpenAI-compatible Chat Completions endpoint (SubAPI in development).

The agent itself is small. The harness (warrantylens/harness.py) wraps it: guarded tools, budgets,
loop detection, context compaction and the event stream. run_claim() ties them together.
"""
import json
import os
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from pydantic_ai import Agent, Tool, ToolOutput
from pydantic_ai.capabilities import ProcessHistory
from pydantic_ai.usage import UsageLimits

from warrantylens import store, tools, tracing
from warrantylens.harness import Run, Settings, parse_faults, stop_reason
from warrantylens.prompts import SYSTEM_PROMPT
from warrantylens.schema import Decision

TRACE_DIR = Path(__file__).resolve().parent.parent / "traces"


def build_agent(run: Run) -> Agent:
    from openai import AsyncOpenAI
    from pydantic_ai.models.openai import OpenAIChatModel
    from pydantic_ai.providers.openai import OpenAIProvider

    load_dotenv()
    # The OpenAI client retries transient model errors (429, 5xx, connection) with exponential backoff.
    # Week 3 baseline: about 8% of model calls through SubAPI failed (HTTP 500 or a dropped connection), which killed 26% of
    # claims (run_error, the biggest failure category). A failed call returns no answer, so retrying it costs
    # little allowance. Up to 2 retries; WL_MODEL_RETRIES=0 restores the old behaviour.
    client = AsyncOpenAI(base_url=os.environ["OPENAI_BASE_URL"], api_key=os.environ["OPENAI_API_KEY"],
                         max_retries=int(os.environ.get("WL_MODEL_RETRIES", "2")),
                         timeout=float(os.environ.get("WL_MODEL_TIMEOUT_S", "180")))
    model = OpenAIChatModel(os.environ["OPENAI_MODEL"], provider=OpenAIProvider(openai_client=client))
    # WL_WEAKEN breaks the agent on purpose, only to prove the evals notice (Week 3). Never set in normal use.
    weaken = os.environ.get("WL_WEAKEN", "")
    agent_tools = [fn for fn in tools.TOOLS if not (weaken == "no_history_tool" and fn.__name__ == "check_recovery_history")]
    # strict=False everywhere: SubAPI emulates tool calling and rejects strict JSON schemas.
    return Agent(
        model,
        instructions=SYSTEM_PROMPT,
        tools=[Tool(run.wrap(fn), strict=False) for fn in agent_tools],
        output_type=ToolOutput(Decision, strict=False),
        model_settings={"parallel_tool_calls": False},
        retries=2,
        capabilities=[ProcessHistory(run.history_processor())],
    )


def check_grounding(decision: Decision, tool_log: list) -> list[str]:
    """Every value in the decision must be backed by a tool result from this run. Returns the problems found."""
    ok = [c for c in tool_log if isinstance(c["result"], dict) and c["result"].get("ok", True)]
    calls = {name: [c for c in ok if c["tool"] == name] for name in
             ("get_claim", "check_recovery_history", "check_supplier_contract")}
    contract = [c["result"] for c in calls["check_supplier_contract"]
                if c["args"].get("part_number", "").strip() == (decision.part_number or "")]
    status = contract[-1].get("status") if contract else None
    errors = []

    if decision.reason_code == "CLAIM_NOT_FOUND":
        if not any(c["result"].get("found") is False for c in calls["get_claim"]):
            errors.append("CLAIM_NOT_FOUND but get_claim never returned found=false")
    elif decision.reason_code == "DUPLICATE_CLAIM":
        if not any(c["result"].get("already_recovered") for c in calls["check_recovery_history"]):
            errors.append("DUPLICATE_CLAIM but no recovery history match was returned")
    elif decision.reason_code == "TOOL_UNAVAILABLE":
        if not any(c["status"] == "failed" for c in tool_log):
            errors.append("TOOL_UNAVAILABLE but no tool failed in this run")
    else:
        required = {"COVERED_IN_WINDOW": "COVERED", "OUTSIDE_WARRANTY_WINDOW": "OUTSIDE_WINDOW",
                    "IN_HOUSE_PART": "IN_HOUSE_PART", "NO_CONTRACT": "NO_CONTRACT"}.get(decision.reason_code)
        if required and status != required:
            errors.append(f"{decision.reason_code} needs contract status {required}, tool returned {status}")

    if decision.decision == "RECOVER" and status == "COVERED":
        if decision.amount != contract[-1]["amount_owed"]:
            errors.append(f"amount {decision.amount} != amount_owed {contract[-1]['amount_owed']}")
        if decision.supplier != contract[-1]["supplier"]:
            errors.append(f"supplier {decision.supplier!r} != tool supplier {contract[-1]['supplier']!r}")
    if decision.supplier and not any(c["result"].get("supplier") == decision.supplier
                                     for c in calls["check_supplier_contract"]):
        errors.append(f"supplier {decision.supplier!r} does not appear in any tool result")
    return errors


def draft_recovery_claim(decision: Decision) -> dict | None:
    """A recovery claim is only drafted, never sent: a human approves it first."""
    if decision.decision != "RECOVER":
        return None
    return {
        "status": "PENDING_HUMAN_APPROVAL",
        "to_supplier": decision.supplier,
        "claim_id": decision.claim_id,
        "part_number": decision.part_number,
        "amount": decision.amount,
        "basis": decision.explanation,
    }


def run_claim(claim_id: str, save_trace: bool = True, persist: bool = True, faults: dict | None = None,
              on_event=None, settings: Settings | None = None) -> dict:
    """Run the agent on one claim. Returns the trace (decision, draft, guards, step-by-step log with cost)."""
    load_dotenv()
    settings = settings or Settings.from_env()
    faults = faults if faults is not None else parse_faults(os.environ.get("WL_FAULTS"))
    run = Run(claim_id=claim_id, settings=settings, faults=faults, on_event=on_event)
    run_id = f"{claim_id}-{datetime.now().strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:4]}"
    run.emit("run_start", run_id=run_id, claim_id=claim_id, faults=faults, retry_engine=settings.retry_engine,
             langfuse=tracing.enabled(), budget={"model_calls": settings.max_model_calls, "tokens": settings.max_run_tokens,
                     "cost_usd": settings.max_run_cost_usd})

    with tracing.langfuse_run(claim_id, run_id, faults, settings.retry_engine) as lf:
        start = time.perf_counter()
        decision, error, stopped = None, None, None
        try:
            agent = build_agent(run)
            # PydanticAI's limits are only a backstop, one step above our own caps. At the same value they
            # fired first (seen 2026-12-11): the stop skipped our guard and the last model call went uncounted.
            result = agent.run_sync(f"Claim ID: {claim_id}", usage_limits=UsageLimits(
                request_limit=settings.max_model_calls + 1, total_tokens_limit=settings.max_run_tokens * 2))
            decision = result.output
            run.last_messages = result.all_messages()
        except Exception as e:  # keep the partial trace so failures can be inspected
            found = stop_reason(e)
            if found:
                stopped = {"kind": found[0], "message": found[1]}
                if not any(g["kind"] in ("budget_stop", "loop_stopped") for g in run.guards):
                    run.guard("budget_stop" if found[0] == "BUDGET_EXCEEDED" else "loop_stopped", found[1])
            else:
                error = f"{type(e).__name__}: {e}"
        total_ms = (time.perf_counter() - start) * 1000
        run.sync_model_steps(run.last_messages)

        grounding = check_grounding(decision, run.tool_log) if decision else []
        if decision:
            run.emit("decision", decision=decision.model_dump())
            run.emit("grounding", ok=not grounding, errors=grounding)
        for g in grounding:
            run.guard("grounding_blocked", g)

        status = "STOPPED" if stopped else "ERROR" if error else "BLOCKED" if grounding else "COMPLETED"
        t = run.totals()
        trace = {
            "run_id": run_id,
            "claim_id": claim_id,
            "model": os.environ.get("OPENAI_MODEL"),
            "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "status": status,
            "decision": decision.model_dump() if decision else None,
            "grounding_errors": grounding,
            "error": error,
            "stopped": stopped,
            "faults": faults,
            "retry_engine": settings.retry_engine,
            "guards": run.guards,
            "context": run.context,
            "budget": {"model_calls": settings.max_model_calls, "tokens": settings.max_run_tokens,
                       "cost_usd": settings.max_run_cost_usd},
            "pricing": {"input_per_mtok": settings.price_in_per_mtok, "output_per_mtok": settings.price_out_per_mtok},
            "totals": {
                "model_calls": t["model_calls"],
                "tool_calls": len(run.tool_log),
                "tool_retries": sum(max(c["attempts"] - 1, 0) for c in run.tool_log),
                "output_retries": run.output_retries(),
                "input_tokens": t["input_tokens"],
                "output_tokens": t["output_tokens"],
                "cost_usd": t["cost_usd"],
                "latency_ms": round(total_ms),
            },
            "steps": _steps(run),
        }
        trace["draft"] = draft_recovery_claim(decision) if decision and not grounding else None
        lf.finish(trace)
    trace["langfuse_url"] = lf.url
    if save_trace:
        TRACE_DIR.mkdir(exist_ok=True)
        trace["trace_file"] = str(TRACE_DIR / f"{run_id}.json")
    if persist:
        store.save_run(trace)
        if trace["draft"]:
            saved = store.create_draft(trace)
            trace["draft"].update(draft_id=saved["draft_id"], already_exists=saved.get("already_exists", False))
    if trace["draft"]:
        run.emit("draft", draft=trace["draft"])
    run.emit("run_end", status=status, totals=trace["totals"], stopped=stopped, error=error,
             langfuse_url=trace["langfuse_url"], retry_engine=settings.retry_engine)
    trace["events"] = run.events
    if save_trace:
        Path(trace["trace_file"]).write_text(json.dumps(trace, indent=2, default=str), encoding="utf-8")
    return trace


def _steps(run: Run) -> list:
    """Model calls and tool calls in the order they happened, numbered."""
    steps = sorted(run.model_steps + run.tool_log, key=lambda s: (s.get("t_ms") or 0, s["type"] == "tool_call"))
    for i, s in enumerate(steps, 1):
        s["step"] = i
    return steps
