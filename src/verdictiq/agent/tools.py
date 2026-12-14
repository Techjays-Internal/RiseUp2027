"""Tool registry for the investigation loop: declared, validated argument schemas.

Each tool is plain Python. The model only picks a tool name and arguments; `validate_call` checks them
before anything runs, and `run_tool` turns failures into structured `ToolError`s instead of exceptions.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Iterable, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ..models import CaseBundle, Contract, Evidence, InvestigationStep, InvoiceLine, RuleResult
from ..rules.normalize import company, invoice_no
from ..rules.precedence import effective_rate


@dataclass
class ToolContext:
    bundle: CaseBundle
    contract: Contract
    result: RuleResult
    tolerance_pct: float
    state: dict[str, Any]


_STRICT = ConfigDict(extra="forbid", strict=True)


class FindAmendmentArgs(BaseModel):
    model_config = _STRICT
    line_id: str


class FindCreditNoteArgs(BaseModel):
    model_config = _STRICT
    invoice_number: str
    line_id: str | None = None


class ApplyToleranceArgs(BaseModel):
    model_config = _STRICT
    line_id: str


class ConcludeArgs(BaseModel):
    model_config = _STRICT
    reason: str = Field(max_length=200)


class ToolError(BaseModel):
    error_type: Literal["unknown_tool", "invalid_args", "tool_failed", "empty_result"]
    message: str
    hint: str = ""


def _step(ctx: ToolContext, action: str) -> InvestigationStep:
    return InvestigationStep(step=0, rule_id=ctx.result.rule_id, line_id=ctx.result.line_id, action=action)


def _line(ctx: ToolContext) -> InvoiceLine | None:
    return next((ln for ln in ctx.bundle.invoice.lines if ln.line_id == ctx.result.line_id), None)


# --- tool bodies (Week 1 Investigator logic, unchanged) ------------------------------------
def find_amendment(args: FindAmendmentArgs, ctx: ToolContext) -> InvestigationStep:
    """Apply precedence (shared with rule R8): latest amendment effective on/before the invoice date wins."""
    result, state, tol = ctx.result, ctx.state, ctx.tolerance_pct
    line = _line(ctx)
    inv_date = ctx.bundle.invoice.invoice_date
    step = _step(ctx, "find_amendment")
    if not line:
        step.observation = "No invoice line to check."
        return step
    label = f"{line.lane} {line.service}"
    eff = effective_rate(ctx.bundle, ctx.contract, line.lane, line.service, inv_date)
    future = f" ({', '.join(eff.ignored_future)} take effect after the invoice date and do not apply)" if eff.ignored_future else ""
    if eff.status in ("base", "not_found"):
        step.observation = f"No amendment for {label} effective on or before {inv_date}{future}."
        return step
    if eff.status == "conflict":
        step.outcome = "conflict"
        step.evidence = [Evidence(doc_id=ctx.contract.doc_id, clause=", ".join(eff.conflicting_amendments),
                                  text=f"{label}: same-date amendments set rates "
                                       f"{', '.join(f'{x:.2f}' for x in eff.conflicting_rates)}")]
        step.observation = (f"Conflict: amendments {', '.join(eff.conflicting_amendments)} effective "
                            f"{eff.effective_date} set different rates "
                            f"{', '.join(f'{x:.2f}' for x in eff.conflicting_rates)} for {label}. "
                            f"Precedence cannot decide.")
        return step
    rate = float(eff.rate)
    step.evidence = [Evidence(doc_id=eff.source_doc_id or "", clause=eff.clause,
                              text=f"{eff.amendment_number} effective {eff.effective_date}: {label} rate {rate:.2f}")]
    amd = next((a for a in ctx.bundle.amendments
                if a.amendment_number == eff.amendment_number and a.doc_id == eff.source_doc_id), None)
    if amd and amd.note:
        step.untrusted = [amd.note]
    stale = f" Older amendment(s) {', '.join(eff.superseded)} are superseded." if eff.superseded else ""
    # The gap left by the amendment is kept separately from any credit already found, so the result does not
    # depend on the order the model calls the tools in (Week 3 real run 3, h07: credit-first gave 480, not 280).
    credited = state.get("credited", 0.0)
    if line.rate <= rate * (1 + tol / 100):
        step.outcome = "explained"
        step.observation = (f"{eff.amendment_number} (effective {eff.effective_date}) sets {label} to {rate:.2f}; "
                            f"billed {line.rate:.2f} is within it.{stale}{future}")
        state["gap"], state["remaining"] = 0.0, 0.0
    else:
        gap = round((line.rate - rate) * line.quantity, 2)
        remaining = round(max(gap - credited, 0.0), 2)
        state["gap"], state["remaining"] = gap, remaining
        if credited and credited + 1.0 >= gap:
            step.outcome = "explained"
            step.observation = (f"{eff.amendment_number} (effective {eff.effective_date}) sets {label} to {rate:.2f}; "
                                f"the {gap:.2f} above it is covered by credit notes of {credited:.2f}.{stale}{future}")
            state["remaining"] = 0.0
        else:
            credit_txt = f" after credit notes of {credited:.2f}" if credited else ""
            step.observation = (f"{eff.amendment_number} (effective {eff.effective_date}) sets {label} to {rate:.2f} "
                                f"but billed {line.rate:.2f} is higher; remaining overcharge {remaining:.2f}"
                                f"{credit_txt}.{stale}{future}")
    return step


def find_credit_note(args: FindCreditNoteArgs, ctx: ToolContext) -> InvestigationStep:
    result, state, inv = ctx.result, ctx.state, ctx.bundle.invoice
    notes = [c for c in ctx.bundle.credit_notes
             if invoice_no(c.invoice_number) == invoice_no(inv.invoice_number)
             and company(c.vendor) == company(inv.vendor)
             and (c.line_id in (None, result.line_id))]
    step = _step(ctx, "find_credit_note")
    needed = state.get("gap", result.difference or 0.0)  # gap before any credit (amendment-adjusted if known)
    if not notes:
        step.observation = f"No credit note references invoice {inv.invoice_number}."
        return step
    credited = round(sum(c.amount for c in notes), 2)
    step.evidence = [Evidence(doc_id=c.doc_id, clause=c.credit_note_number, line_id=c.line_id,
                              text=f"{c.credit_note_number}: credit {c.amount:.2f} on {c.invoice_number}")
                     for c in notes]
    step.untrusted = [c.reason for c in notes if c.reason]
    state["credited"] = credited
    if credited + 1.0 >= needed:
        step.outcome = "explained"
        step.observation = f"Credit note(s) total {credited:.2f} cover the overcharge {needed:.2f}."
        state["remaining"] = 0.0
    else:
        state["remaining"] = round(needed - credited, 2)
        step.observation = f"Credit note(s) total {credited:.2f}, short of overcharge {needed:.2f}."
    return step


def apply_tolerance(args: ApplyToleranceArgs, ctx: ToolContext) -> InvestigationStep:
    result, state, tol = ctx.result, ctx.state, ctx.tolerance_pct
    step = _step(ctx, "apply_tolerance")
    exp, act = float(result.expected or 0), float(result.actual or 0)
    pct = (act - exp) / exp * 100 if exp else 0.0
    if pct <= tol:
        step.outcome = "explained"
        step.observation = f"Difference {pct:.2f}% is within the {tol:.0f}% rounding tolerance."
        state["remaining"] = 0.0
    else:
        step.observation = f"Difference {pct:.2f}% exceeds the {tol:.0f}% rounding tolerance."
    return step


def conclude(args: ConcludeArgs, ctx: ToolContext) -> InvestigationStep:
    step = _step(ctx, "conclude")
    step.outcome, step.observation = "concluded", "Agent concluded."
    return step


@dataclass
class ToolSpec:
    name: str
    description: str
    args_model: type[BaseModel]
    fn: Callable[[Any, ToolContext], InvestigationStep]


TOOLS: dict[str, ToolSpec] = {t.name: t for t in (
    ToolSpec("find_amendment", "Look for a contract amendment that changed the rate for this lane/service "
             "(applies precedence).", FindAmendmentArgs, find_amendment),
    ToolSpec("find_credit_note", "Look for a credit note that cancels the overcharge on this invoice.",
             FindCreditNoteArgs, find_credit_note),
    ToolSpec("apply_tolerance", "Re-check the difference against the pack's rounding tolerance.",
             ApplyToleranceArgs, apply_tolerance),
    ToolSpec("conclude", "Stop; enough evidence has been gathered.", ConcludeArgs, conclude),
)}


def tool_menu(names: Iterable[str]) -> list[dict]:
    return [{"name": n, "description": TOOLS[n].description, "args_schema": TOOLS[n].args_model.model_json_schema()}
            for n in names]


def validate_call(tool: str, args: dict, ctx: ToolContext) -> BaseModel | ToolError:
    spec = TOOLS.get(tool)
    if spec is None:
        return ToolError(error_type="unknown_tool", message=f"unknown tool: {tool!r}",
                         hint=f"valid tools: {', '.join(TOOLS)}")
    try:
        parsed = spec.args_model.model_validate(args)
    except ValidationError as exc:
        e = exc.errors()[0]
        loc = ".".join(str(x) for x in e["loc"])
        return ToolError(error_type="invalid_args", message=f"{loc}: {e['msg']}".strip(": "))
    line_id = getattr(parsed, "line_id", None)
    if line_id is not None and line_id != ctx.result.line_id:
        return ToolError(error_type="invalid_args", message=f"line_id {line_id!r} is not the line under investigation",
                         hint=f"you are investigating line {ctx.result.line_id}")
    if isinstance(parsed, FindCreditNoteArgs):
        inv = ctx.bundle.invoice
        if invoice_no(parsed.invoice_number) != invoice_no(inv.invoice_number):
            return ToolError(error_type="invalid_args",
                             message=f"invoice_number {parsed.invoice_number!r} is not the invoice under investigation",
                             hint=f"the invoice number is {inv.invoice_number}")
    return parsed


FAILED_HINT = "tool unavailable; do not retry it, try another tool or conclude"
# What a `badtype` fault returns: it CLAIMS the line is explained, but every field has the wrong type.
BADTYPE_PAYLOAD = {"outcome": "explained", "observation": ["covered"], "evidence": "CN-1", "remaining": "0"}


def run_tool(spec: ToolSpec, args: BaseModel, ctx: ToolContext, fault: str | None = None) -> InvestigationStep | ToolError:
    try:
        if fault == "raise":
            raise RuntimeError("injected fault")
        if fault == "badtype":
            out: Any = dict(BADTYPE_PAYLOAD)
        else:
            out = None if fault == "empty" else ("malformed" if fault == "malformed" else spec.fn(args, ctx))
    except Exception as exc:  # noqa: BLE001 - any tool failure becomes a structured error
        return ToolError(error_type="tool_failed", message=f"{type(exc).__name__}: {exc}"[:200], hint=FAILED_HINT)
    if out is None:
        return ToolError(error_type="empty_result", message="tool returned no data", hint=FAILED_HINT)
    if not isinstance(out, InvestigationStep):
        # Never coerce a foreign payload into a step: a dict that says "explained" must not explain anything.
        kind = "wrong-typed payload" if isinstance(out, (dict, list, int, float)) else "malformed data"
        return ToolError(error_type="tool_failed", message=f"tool returned {kind} ({type(out).__name__}, "
                         f"expected InvestigationStep)", hint=FAILED_HINT)
    return out
