"""WarrantyLens agent: PydanticAI over an OpenAI-compatible Chat Completions endpoint (SubAPI in development)."""
import functools
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from openai import AsyncOpenAI
from pydantic_ai import Agent, Tool, ToolOutput
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.usage import UsageLimits

from warrantylens import tools
from warrantylens.prompts import SYSTEM_PROMPT
from warrantylens.schema import Decision

MAX_MODEL_CALLS = 8
TRACE_DIR = Path(__file__).resolve().parent.parent / "traces"


def _timed(fn, log):
    """Wrap a tool so each call's arguments, result and latency go into the run's tool log."""
    @functools.wraps(fn)
    def wrapper(**kwargs):
        start = time.perf_counter()
        result = fn(**kwargs)
        log.append({"tool": fn.__name__, "args": kwargs, "result": result,
                    "latency_ms": round((time.perf_counter() - start) * 1000, 2)})
        return result
    return wrapper


def build_agent(tool_log: list) -> Agent:
    load_dotenv()
    client = AsyncOpenAI(base_url=os.environ["OPENAI_BASE_URL"], api_key=os.environ["OPENAI_API_KEY"],
                         max_retries=0, timeout=180)
    model = OpenAIChatModel(os.environ["OPENAI_MODEL"], provider=OpenAIProvider(openai_client=client))
    # strict=False everywhere: SubAPI emulates tool calling and rejects strict JSON schemas.
    return Agent(
        model,
        instructions=SYSTEM_PROMPT,
        tools=[Tool(_timed(fn, tool_log), strict=False) for fn in tools.TOOLS],
        output_type=ToolOutput(Decision, strict=False),
        model_settings={"parallel_tool_calls": False},
        retries=2,
    )


def check_grounding(decision: Decision, tool_log: list) -> list[str]:
    """Every value in the decision must be backed by a tool result from this run. Returns the problems found."""
    calls = {name: [c for c in tool_log if c["tool"] == name] for name in
             ("get_claim", "check_recovery_history", "check_supplier_contract")}
    contract = [c["result"] for c in calls["check_supplier_contract"]
                if c["args"].get("part_number", "").strip() == (decision.part_number or "")]
    status = contract[-1]["status"] if contract else None
    errors = []

    if decision.reason_code == "CLAIM_NOT_FOUND":
        if not any(c["result"].get("found") is False for c in calls["get_claim"]):
            errors.append("CLAIM_NOT_FOUND but get_claim never returned found=false")
    elif decision.reason_code == "DUPLICATE_CLAIM":
        if not any(c["result"].get("already_recovered") for c in calls["check_recovery_history"]):
            errors.append("DUPLICATE_CLAIM but no recovery history match was returned")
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


def _build_trace(claim_id, messages, tool_log, decision, grounding, total_ms, error=None):
    steps, tool_iter = [], iter(tool_log)
    for msg in messages:
        if not isinstance(msg, ModelResponse):
            continue
        calls = [p for p in msg.parts if isinstance(p, ToolCallPart)]
        steps.append({
            "type": "model_call",
            "latency_ms": round(msg.duration * 1000) if isinstance(msg.duration, (int, float)) else
                          (round(msg.duration.total_seconds() * 1000) if msg.duration else None),
            "input_tokens": msg.usage.input_tokens,
            "output_tokens": msg.usage.output_tokens,
            "text": " ".join(p.content for p in msg.parts if isinstance(p, TextPart)) or None,
            "requested": [{"tool": c.tool_name, "args": c.args_as_dict()} for c in calls],
        })
        for c in calls:
            if c.tool_name in {fn.__name__ for fn in tools.TOOLS}:
                logged = next(tool_iter, None)
                if logged:
                    steps.append({"type": "tool_call", **logged})
    for i, s in enumerate(steps, 1):
        s["step"] = i
    model_steps = [s for s in steps if s["type"] == "model_call"]
    return {
        "claim_id": claim_id,
        "model": os.environ.get("OPENAI_MODEL"),
        "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "decision": decision.model_dump() if decision else None,
        "grounding_errors": grounding,
        "error": error,
        "totals": {
            "model_calls": len(model_steps),
            "tool_calls": sum(s["type"] == "tool_call" for s in steps),
            "input_tokens": sum(s["input_tokens"] or 0 for s in model_steps),
            "output_tokens": sum(s["output_tokens"] or 0 for s in model_steps),
            "latency_ms": round(total_ms),
        },
        "steps": steps,
    }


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


def run_claim(claim_id: str, save_trace: bool = True) -> dict:
    """Run the agent on one claim. Returns the trace (decision, draft, grounding errors, step-by-step log)."""
    tool_log: list = []
    agent = build_agent(tool_log)
    start = time.perf_counter()
    decision, messages, error = None, [], None
    try:
        result = agent.run_sync(f"Claim ID: {claim_id}", usage_limits=UsageLimits(request_limit=MAX_MODEL_CALLS))
        decision, messages = result.output, result.all_messages()
    except Exception as e:  # keep the partial trace so failures can be inspected
        error = f"{type(e).__name__}: {e}"
    total_ms = (time.perf_counter() - start) * 1000

    grounding = check_grounding(decision, tool_log) if decision else []
    trace = _build_trace(claim_id, messages, tool_log, decision, grounding, total_ms, error)
    trace["draft"] = draft_recovery_claim(decision) if decision and not grounding else None
    if save_trace:
        TRACE_DIR.mkdir(exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        path = TRACE_DIR / f"{claim_id}-{stamp}.json"
        path.write_text(json.dumps(trace, indent=2, default=str), encoding="utf-8")
        trace["trace_file"] = str(path)
    return trace
