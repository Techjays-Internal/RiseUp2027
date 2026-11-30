"""Human-readable month-end report for the accountant, rendered from the workspace (numbers come from code)."""

from __future__ import annotations

from .data import CaseData
from .domain import inr
from .tools import Workspace

ACTION = {
    "MATCHED": "Claim",
    "TYPO_MATCH": "Claim; correct the books entry",
    "VALUE_MISMATCH": "Claim the lower ITC; ask supplier to amend",
    "FILED_LATE": "Claim next period",
    "NOT_FILED": "Hold; chase supplier",
    "DUPLICATE_IN_BOOKS": "Delete the duplicate entry",
    "MISSING_IN_BOOKS": "Get the bill from the client and record it",
}


def render_report(case: CaseData, ws: Workspace, result: dict) -> str:
    s, m = result["summary"], result["metrics"]
    out = [
        f"# ITC reconciliation: {case.client_name}, {case.period}",
        "",
        f"Engine `{result['engine']}` · model `{result['model']}` · stop: **{result['stop_reason']}** · "
        f"{m['llm_calls']} model calls · {m['tool_calls']} tool calls · {m['prompt_tokens']:,}+{m['completion_tokens']:,} tokens · {m['wall_ms'] / 1000:.1f}s",
        "",
        "## ITC position",
        "",
        "| | Amount |",
        "|---|---:|",
        f"| ITC in books | {inr(s['books_itc'])} |",
        f"| **Safe to claim now** | **{inr(s['claim_now'])}** |",
        f"| At risk (chase suppliers) | {inr(s['at_risk'])} |",
        f"| Claim next period (filed late) | {inr(s['claim_next_period'])} |",
        f"| Not claimable (duplicate entries) | {inr(s['not_claimable'])} |",
        f"| In GSTR-2B but missing in books | {inr(s['unrecorded_in_books'])} |",
    ]
    if s["undecided"]:
        out.append(f"| ⚠ Undecided | {inr(s['undecided'])} |")
    out += ["", "## Rows that need attention", "", "| Row | Supplier | Invoice | ITC | Decision | Linked | Action | Evidence |", "|---|---|---|---:|---|---|---|---|"]
    for d in sorted(ws.decisions.values(), key=lambda d: d.row_id):
        if d.category == "MATCHED":
            continue
        r = case.row(d.row_id)
        out.append(f"| {r.id} | {r.supplier_name} | {r.invoice_no} | {inr(r.itc)} | {d.category} | {d.linked_id or ''} | {ACTION[d.category]} | {d.note} |")
    for rid in ws.open_rows():
        r = case.row(rid)
        out.append(f"| {r.id} | {r.supplier_name} | {r.invoice_no} | {inr(r.itc)} | ⚠ OPEN | | Review manually | |")
    matched = sum(1 for d in ws.decisions.values() if d.category == "MATCHED")
    out += ["", f"{matched} other rows matched exactly and are not listed.", "", "## Email drafts (not sent; review before sending)", ""]
    if not ws.drafts:
        out.append("None.")
    for d in ws.drafts.values():
        out += [f"**To:** {d.to}  ", f"**Subject:** {d.subject}", "", "```", d.body, "```", ""]
    out += ["", "## Agent's summary", "", result["final_message"] or "_(none)_", ""]
    return "\n".join(out)
