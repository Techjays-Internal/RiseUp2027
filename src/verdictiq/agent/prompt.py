"""Context policy for the investigate prompt: fenced untrusted text, last steps in full, hard size cap."""
from __future__ import annotations

import json

from ..models import Contract, Invoice, InvestigationStep, RuleResult

OBS_CAP = 300  # error observations can echo model args or exception text: cap every observation


def _cap_args(args: dict) -> object:
    """Model-chosen args are echoed back: cap their serialised size like observations."""
    text = json.dumps(args, default=str)
    return args if len(text) <= OBS_CAP else text[:OBS_CAP]


def compact_steps(steps: list[InvestigationStep], keep: int = 3) -> list[dict]:
    """Last `keep` steps in full (document text fenced as untrusted_text); older ones as one-line summaries."""
    cut = max(len(steps) - keep, 0)
    out: list[dict] = [{"summary": f"{s.action} → {s.outcome}"} for s in steps[:cut]]
    out += [{"tool": s.action, "args": _cap_args(s.args), "outcome": s.outcome, "observation": s.observation[:OBS_CAP],
             "document_text": [{"untrusted_text": t} for t in s.untrusted]} for s in steps[cut:]]
    return out


def build_investigate_prompt(result: RuleResult, invoice: Invoice, contract: Contract,
                             steps: list[InvestigationStep], remaining_tools: list[str],
                             max_chars: int = 6000) -> str:
    base = {
        "failed_rule": {"rule_id": result.rule_id, "description": result.description, "line_id": result.line_id,
                        "expected": result.expected, "actual": result.actual, "difference": result.difference,
                        "calculation": result.calculation},
        "invoice": {"number": invoice.invoice_number, "date": str(invoice.invoice_date)},  # no free text
        "contract": {"number": contract.contract_number,
                     "term": f"{contract.effective_from}..{contract.effective_to}"},
    }
    text = ""
    for keep in range(3, -1, -1):  # shrink: demote the oldest full steps to summaries until it fits
        text = json.dumps({**base, "steps_taken": compact_steps(steps, keep), "remaining_tools": remaining_tools},
                          default=str)
        if len(text) <= max_chars:
            return text
    return text[:max_chars - 14] + "…[truncated]"
