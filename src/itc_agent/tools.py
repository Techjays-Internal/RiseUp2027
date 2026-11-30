"""The agent's tools and the per-run workspace they act on.

Principle: the model decides, code calculates. Tools return evidence (matches, candidates, supplier
facts) and do all arithmetic. The model only chooses a category for each open row and which
supplier to chase. Every tool argument is validated with pydantic before it runs, and validation
errors go back to the model as plain sentences it can act on.
"""

from __future__ import annotations

import json
import time
from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Callable, Literal

from pydantic import BaseModel, Field, ValidationError

from .data import CaseData, Invoice
from .domain import gstin_relation, gstin_valid, inr, invoice_features

Category = Literal[
    "MATCHED",
    "TYPO_MATCH",
    "VALUE_MISMATCH",
    "FILED_LATE",
    "NOT_FILED",
    "DUPLICATE_IN_BOOKS",
    "MISSING_IN_BOOKS",
]

AGENT_CATEGORIES = {
    "TYPO_MATCH": "same invoice as a GSTR-2B row; books have a typo/format difference in invoice no, GSTIN or date. Claim now; fix books.",
    "VALUE_MISMATCH": "same invoice as a GSTR-2B row but taxable value or rate differs. Claim the lower ITC; chase supplier if books ITC is higher.",
    "FILED_LATE": "not in this period's 2B but the same invoice is in NEXT period's 2B. Claim it next period; no chase.",
    "NOT_FILED": "supplier has not reported it in either 2B. ITC at risk; chase supplier.",
    "DUPLICATE_IN_BOOKS": "same invoice entered twice in books. Not claimable; delete the extra entry.",
    "MISSING_IN_BOOKS": "a GSTR-2B row with no entry in books. Ask the client for the bill.",
}
CHASE_CATEGORIES = {"NOT_FILED", "VALUE_MISMATCH"}


class Decision(BaseModel):
    row_id: str
    category: Category
    linked_id: str | None = None
    note: str = ""
    decided_by: Literal["code", "agent"] = "agent"


class EmailDraft(BaseModel):
    gstin: str
    to: str
    subject: str
    body: str
    row_ids: list[str]


# ----------------------------------------------------------------------------------------------
# Tool argument schemas (shared by the raw loop and the LangGraph agent)
# ----------------------------------------------------------------------------------------------


class NoArgs(BaseModel):
    pass


class FindCandidatesArgs(BaseModel):
    row_ids: list[str] = Field(
        description="Open rows to investigate: book rows (B..) and/or unmatched GSTR-2B rows (G..). Batch them in one call.",
        min_length=1,
    )


class GetSupplierArgs(BaseModel):
    gstin: str = Field(description="Supplier GSTIN exactly as it appears on the row")


class DecisionIn(BaseModel):
    row_id: str = Field(description="B.. book row, or G.. GSTR-2B row (only for MISSING_IN_BOOKS)")
    category: Literal["TYPO_MATCH", "VALUE_MISMATCH", "FILED_LATE", "NOT_FILED", "DUPLICATE_IN_BOOKS", "MISSING_IN_BOOKS"]
    linked_id: str | None = Field(
        default=None,
        description="TYPO_MATCH/VALUE_MISMATCH: the G.. row. FILED_LATE: the N.. row. DUPLICATE_IN_BOOKS: the B.. row it duplicates. Otherwise null.",
    )
    note: str = Field(default="", description="One short sentence: the evidence for this decision")


class RecordDecisionsArgs(BaseModel):
    decisions: list[DecisionIn] = Field(min_length=1)


class DraftEmailArgs(BaseModel):
    gstin: str = Field(description="Supplier GSTIN to write to")
    row_ids: list[str] = Field(description="Book rows (B..) for this supplier that need action", min_length=1)
    note: str = Field(default="", description="Optional one-line personal note to add to the email")


# ----------------------------------------------------------------------------------------------
# Workspace
# ----------------------------------------------------------------------------------------------


def _exact_key(r: Invoice) -> tuple:
    return (r.gstin, r.invoice_no.upper().replace(" ", ""), r.taxable_value, r.gst_rate)


class Workspace:
    """All state for one reconciliation run. Tools read and write it; the report is rendered from it."""

    def __init__(self, case: CaseData):
        self.case = case
        self.decisions: dict[str, Decision] = {}
        self.drafts: dict[str, EmailDraft] = {}
        self.exact_done = False
        self.disabled_tools: set[str] = set()  # ablation switch: prove the evals notice a weakened agent

    # -- helpers ---------------------------------------------------------------------------
    def _linked_2b(self) -> dict[str, str]:
        """G/N row id -> book row id that claims it."""
        out = {}
        for d in self.decisions.values():
            if d.linked_id and d.linked_id[0] in "GN" and d.category != "DUPLICATE_IN_BOOKS":
                out[d.linked_id] = d.row_id
        return out

    def open_rows(self) -> list[str]:
        linked = self._linked_2b()
        books = [b.id for b in self.case.books if b.id not in self.decisions]
        g = [r.id for r in self.case.gstr2b if r.id not in linked and r.id not in self.decisions]
        return books + g

    def chase_needed(self) -> dict[str, list[str]]:
        """Supplier GSTIN -> book rows that cost ITC and so need a follow-up email."""
        out: dict[str, list[str]] = {}
        for d in sorted(self.decisions.values(), key=lambda d: d.row_id):
            if d.category in CHASE_CATEGORIES and self._loses_itc(d):
                out.setdefault(self.case.row(d.row_id).gstin, []).append(d.row_id)
        return out

    def pending_work(self) -> list[str]:
        """Everything still missing before this reconciliation counts as finished (used by the graph's guard)."""
        todo = []
        if not self.exact_done:
            todo.append("reconcile_exact has not been run")
        if self.open_rows():
            todo.append(f"rows with no decision: {', '.join(self.open_rows())} (use find_candidates, then record_decisions)")
        missing = {g: rows for g, rows in self.chase_needed().items() if g not in self.drafts}
        if missing:
            todo.append("email drafts still needed: " + "; ".join(f"draft_supplier_email(gstin={g}, row_ids={rows})" for g, rows in missing.items()))
        return todo

    def summary(self) -> dict[str, float]:
        s = defaultdict(float)
        c = self.case
        for b in c.books:
            s["books_itc"] += b.itc
            d = self.decisions.get(b.id)
            if d is None:
                s["undecided"] += b.itc
                continue
            linked = c.row(d.linked_id) if d.linked_id else None
            if d.category in ("MATCHED", "TYPO_MATCH"):
                s["claim_now"] += min(b.itc, linked.itc) if linked else b.itc
            elif d.category == "VALUE_MISMATCH":
                g_itc = linked.itc if linked else 0.0
                s["claim_now"] += min(b.itc, g_itc)
                s["at_risk"] += max(0.0, b.itc - g_itc)
            elif d.category == "FILED_LATE":
                s["claim_next_period"] += b.itc
            elif d.category == "NOT_FILED":
                s["at_risk"] += b.itc
            elif d.category == "DUPLICATE_IN_BOOKS":
                s["not_claimable"] += b.itc
        for g in c.gstr2b:
            d = self.decisions.get(g.id)
            if d and d.category == "MISSING_IN_BOOKS":
                s["unrecorded_in_books"] += g.itc
        keys = ["books_itc", "claim_now", "at_risk", "claim_next_period", "not_claimable", "unrecorded_in_books", "undecided"]
        return {k: round(s.get(k, 0.0), 2) for k in keys}

    # -- tools -----------------------------------------------------------------------------
    def reconcile_exact(self) -> dict:
        index: dict[tuple, list[Invoice]] = defaultdict(list)
        for g in self.case.gstr2b:
            index[_exact_key(g)].append(g)
        used: set[str] = set(self._linked_2b())
        matched = 0
        for b in self.case.books:
            if b.id in self.decisions:
                continue
            for g in index.get(_exact_key(b), []):
                if g.id not in used:
                    self.decisions[b.id] = Decision(
                        row_id=b.id, category="MATCHED", linked_id=g.id, note="exact match", decided_by="code"
                    )
                    used.add(g.id)
                    matched += 1
                    break
        self.exact_done = True
        open_ids = set(self.open_rows())
        return {
            "client": f"{self.case.client_name} ({self.case.client_gstin}), period {self.case.period}",
            "books_rows": len(self.case.books),
            "gstr2b_rows": len(self.case.gstr2b),
            "next_period_2b_rows": len(self.case.gstr2b_next),
            "exact_matches_cleared_by_code": matched,
            "open_book_rows": [b.line() for b in self.case.books if b.id in open_ids],
            "open_gstr2b_rows": [g.line() for g in self.case.gstr2b if g.id in open_ids],
            "next": "Call find_candidates with ALL open row ids in one call.",
        }

    def _need_exact(self) -> dict | None:
        if not self.exact_done:
            return {"error": "Call reconcile_exact first: code must clear the exact matches before rows are investigated or decided."}
        return None

    def find_candidates(self, row_ids: list[str]) -> dict:
        if err := self._need_exact():
            return err
        linked = self._linked_2b()
        out: dict[str, Any] = {}
        for rid in row_ids:
            row = self.case.row(rid)
            if row is None:
                out[rid] = {"error": f"Unknown row id {rid}. Use ids from reconcile_exact (B.., G..)."}
                continue
            if row.source == "books":
                pool = [*self.case.gstr2b, *self.case.gstr2b_next]
            elif row.source == "2b":
                pool = list(self.case.books)
            else:
                out[rid] = {"error": "N.. rows are evidence only; investigate B.. or G.. rows."}
                continue
            scored = []
            for cand in pool:
                f = self._compare(row, cand)
                if f["score"] >= 0.5:
                    if cand.source in ("2b", "2b_next") and cand.id in linked:
                        f["already_linked_to"] = linked[cand.id]
                    if cand.source == "books" and cand.id in self.decisions:
                        d = self.decisions[cand.id]
                        f["already_decided"] = f"{d.category}" + (f" -> {d.linked_id}" if d.linked_id else "")
                    scored.append(f)
            scored.sort(key=lambda x: -x["score"])
            entry: dict[str, Any] = {"row": row.line(), "candidates": scored[:3] or "none found in this or next period"}
            if row.source == "books":
                dups = [
                    b.id
                    for b in self.case.books
                    if b.id != row.id and b.gstin == row.gstin and invoice_features(b.invoice_no, row.invoice_no)["same_after_format_cleanup"]
                ]
                if dups:
                    entry["same_invoice_number_elsewhere_in_books"] = dups
                if not gstin_valid(row.gstin):
                    entry["gstin_checksum_valid"] = False
            out[rid] = entry
        return out

    def _compare(self, a: Invoice, b: Invoice) -> dict:
        rel = gstin_relation(a.gstin, b.gstin)
        g_score = {"same": 1.0, "same_pan_other_registration": 0.6}.get(rel, 0.8 if rel.startswith("differs") else 0.0)
        inv = invoice_features(a.invoice_no, b.invoice_no)
        hi = max(a.taxable_value, b.taxable_value) or 1.0
        amt_score = 1 - min(1.0, abs(a.taxable_value - b.taxable_value) / hi)
        score = round(0.35 * g_score + 0.4 * inv["inum_similarity"] + 0.25 * amt_score, 2)
        return {
            "id": b.id,
            "where": {"2b": "this period 2B", "2b_next": "NEXT period 2B", "books": "books"}[b.source],
            "row": b.line(),
            "score": score,
            "gstin": rel,
            **inv,
            "taxable_diff": round(b.taxable_value - a.taxable_value, 2),
            "rate_same": a.gst_rate == b.gst_rate,
            "itc_diff": round(b.itc - a.itc, 2),
            "days_apart": abs((b.invoice_date - a.invoice_date).days),
        }

    def get_supplier(self, gstin: str) -> dict:
        s = self.case.suppliers.get(gstin.upper())
        if s:
            return s.model_dump()
        near = [g for g in self.case.suppliers if gstin_relation(g, gstin.upper()).startswith("differs")]
        return {
            "error": f"{gstin} is not in the supplier master.",
            "gstin_checksum_valid": gstin_valid(gstin.upper()),
            "near_matches": [self.case.suppliers[g].model_dump(include={"gstin", "name"}) for g in near],
        }

    def record_decisions(self, decisions: list[DecisionIn]) -> dict:
        if err := self._need_exact():
            return err
        results, linked = [], self._linked_2b()
        for d in decisions:
            d = DecisionIn.model_validate(d)
            err = self._check_decision(d, linked)
            if err:
                results.append({"row_id": d.row_id, "ok": False, "error": err})
                continue
            self.decisions[d.row_id] = Decision(**d.model_dump(), decided_by="agent")
            if d.linked_id and d.linked_id[0] in "GN" and d.category != "DUPLICATE_IN_BOOKS":
                linked[d.linked_id] = d.row_id
            results.append({"row_id": d.row_id, "ok": True})
        return {"results": results, "still_open": self.open_rows()}

    def _check_decision(self, d: DecisionIn, linked: dict[str, str]) -> str | None:
        row = self.case.row(d.row_id)
        if row is None or row.source == "2b_next":
            return f"{d.row_id} is not a B.. or G.. row of this case."
        existing = self.decisions.get(d.row_id)
        if existing and existing.decided_by == "code":
            return f"{d.row_id} was already cleared as an exact match by code; leave it."
        if row.source == "2b":
            if d.category != "MISSING_IN_BOOKS":
                return f"{d.row_id} is a GSTR-2B row: the only decision for it is MISSING_IN_BOOKS. To pair it with a book row, record the decision on the B.. row instead."
            if d.row_id in linked:
                return f"{d.row_id} is already paired with book row {linked[d.row_id]}, so it is not missing in books."
            return None
        if d.category == "MISSING_IN_BOOKS":
            return "MISSING_IN_BOOKS is only for G.. rows."
        need = {"TYPO_MATCH": "2b", "VALUE_MISMATCH": "2b", "FILED_LATE": "2b_next", "DUPLICATE_IN_BOOKS": "books"}
        if d.category in need:
            target = self.case.row(d.linked_id) if d.linked_id else None
            if target is None or target.source != need[d.category]:
                want = {"2b": "a G.. row", "2b_next": "an N.. row", "books": "another B.. row"}[need[d.category]]
                return f"{d.category} needs linked_id = {want}."
            if target.id == row.id:
                return "A row cannot be linked to itself."
            if need[d.category] != "books" and linked.get(target.id, d.row_id) != d.row_id:
                return f"{target.id} is already paired with {linked[target.id]}. If {d.row_id} is the same invoice as that row, it is a DUPLICATE_IN_BOOKS of it."
        elif d.linked_id:
            return f"{d.category} takes no linked_id."
        return None

    def compute_itc_summary(self) -> dict:
        if err := self._need_exact():
            return err
        s = self.summary()
        counts: dict[str, int] = defaultdict(int)
        for d in self.decisions.values():
            counts[d.category] += 1
        open_rows = self.open_rows()
        chase = self.chase_needed()
        return {
            "itc": {k: inr(v) for k, v in s.items()},
            "check": "books_itc = claim_now + at_risk + claim_next_period + not_claimable + undecided",
            "rows_by_category": dict(counts),
            "still_open": open_rows,
            "suppliers_needing_follow_up": chase,  # gstin -> book rows to include in that supplier's email
            "emails_drafted_for": sorted(self.drafts),
        }

    def _loses_itc(self, d: Decision) -> bool:
        if d.category == "NOT_FILED":
            return True
        b, g = self.case.row(d.row_id), self.case.row(d.linked_id) if d.linked_id else None
        return bool(b and g and b.itc > g.itc)

    def draft_supplier_email(self, gstin: str, row_ids: list[str], note: str = "") -> dict:
        gstin = gstin.upper()
        sup = self.case.suppliers.get(gstin)
        if sup is None:
            return {"error": f"{gstin} is not in the supplier master; use the GSTIN shown on the book row."}
        problems, lines = [], []
        for rid in row_ids:
            b, d = self.case.row(rid), self.decisions.get(rid)
            if b is None or b.source != "books" or b.gstin != gstin:
                problems.append(f"{rid} is not a book row for {gstin}.")
            elif d is None or d.category not in CHASE_CATEGORIES:
                problems.append(f"{rid} is {d.category if d else 'undecided'}; only NOT_FILED or VALUE_MISMATCH rows are chased. Record the decision first.")
            elif d.category == "NOT_FILED":
                lines.append(f"  - Invoice {b.invoice_no} dated {b.invoice_date:%d-%m-%Y}, taxable {inr(b.taxable_value)}, GST {inr(b.itc)}: not visible in our GSTR-2B.")
            else:
                g = self.case.row(d.linked_id)
                lines.append(
                    f"  - Invoice {b.invoice_no} dated {b.invoice_date:%d-%m-%Y}: our copy shows taxable {inr(b.taxable_value)} @ {b.gst_rate:g}% (GST {inr(b.itc)}), "
                    f"your GSTR-1 shows taxable {inr(g.taxable_value)} @ {g.gst_rate:g}% (GST {inr(g.itc)}). Please amend."
                )
        if problems:
            return {"error": " ".join(problems)}
        period = self.case.period
        body = (
            f"Dear {sup.contact_name},\n\n"
            f"While reconciling our purchases for {period} with GSTR-2B, we found the following invoice(s) from "
            f"{sup.name} ({gstin}) that need your attention:\n\n" + "\n".join(lines) + "\n\n"
            "Please upload or amend these in your next GSTR-1/IFF so that we can claim the input tax credit. "
            "Kindly reply once done, or let us know if our records are wrong.\n"
            + (f"\n{note.strip()}\n" if note.strip() else "")
            + f"\nRegards,\nAccounts Team\n{self.case.client_name}"
        )
        self.drafts[gstin] = EmailDraft(
            gstin=gstin,
            to=sup.email,
            subject=f"GST {period}: {len(lines)} invoice(s) need correction in your GSTR-1",
            body=body,
            row_ids=row_ids,
        )
        return {"ok": True, "status": "DRAFT saved for human review (not sent)", "to": sup.email, "invoices": len(lines)}


# ----------------------------------------------------------------------------------------------
# Registry + a single dispatch path used by both engines (validation, timing, tracing)
# ----------------------------------------------------------------------------------------------


@dataclass
class ToolSpec:
    name: str
    description: str
    args: type[BaseModel]
    method: Callable[..., dict]


TOOLS: list[ToolSpec] = [
    ToolSpec(
        "reconcile_exact",
        "Step 1. Clear exact matches between books and this period's GSTR-2B in code. Returns the rows still open.",
        NoArgs,
        Workspace.reconcile_exact,
    ),
    ToolSpec(
        "find_candidates",
        "Evidence for open rows: the closest GSTR-2B rows (this AND next period) for a book row, or closest book rows for a 2B row, with similarity features. Also flags repeated invoice numbers in books and invalid GSTIN checksums.",
        FindCandidatesArgs,
        Workspace.find_candidates,
    ),
    ToolSpec(
        "get_supplier",
        "Supplier master lookup by GSTIN: name, contact, email, filing frequency, notes. Unknown GSTINs return near matches.",
        GetSupplierArgs,
        Workspace.get_supplier,
    ),
    ToolSpec(
        "record_decisions",
        "Record your category decision for one or more open rows (batch them). Invalid decisions are rejected with the reason.",
        RecordDecisionsArgs,
        Workspace.record_decisions,
    ),
    ToolSpec(
        "compute_itc_summary",
        "Compute the ITC totals in code from the recorded decisions, list rows still open and suppliers needing follow-up.",
        NoArgs,
        Workspace.compute_itc_summary,
    ),
    ToolSpec(
        "draft_supplier_email",
        "Save a follow-up email DRAFT (never sent) to one supplier covering all of its NOT_FILED / VALUE_MISMATCH rows. One call per supplier.",
        DraftEmailArgs,
        Workspace.draft_supplier_email,
    ),
]
TOOLS_BY_NAME = {t.name: t for t in TOOLS}


def run_tool(ws: Workspace, tracer, name: str, args: dict | None) -> str:
    """Validate args, run the tool, trace it, and return a JSON string for the model."""
    t0 = time.perf_counter()
    spec = TOOLS_BY_NAME.get(name) if name not in ws.disabled_tools else None
    error = None
    if spec is None:
        result: dict = {"error": f"Unknown tool {name}. Available: {', '.join(t.name for t in active_tools(ws))}"}
        error = "unknown_tool"
    else:
        try:
            parsed = spec.args.model_validate(args or {})
            args = parsed.model_dump()  # trace the validated, JSON-friendly form
            result = spec.method(ws, **{k: getattr(parsed, k) for k in type(parsed).model_fields})
            if isinstance(result, dict) and "error" in result:
                error = "tool_rejected"
        except ValidationError as e:
            msgs = "; ".join(f"{'.'.join(str(x) for x in er['loc'])}: {er['msg']}" for er in e.errors())
            result = {"error": f"Invalid arguments for {name}: {msgs}"}
            error = "invalid_arguments"
        except Exception as e:  # a tool bug must not crash the run; the model gets a usable message
            result = {"error": f"{name} failed: {type(e).__name__}: {e}"}
            error = "tool_exception"
    text = json.dumps(result, ensure_ascii=False, default=str)
    if tracer is not None:
        tracer.tool_call(name, args, text, (time.perf_counter() - t0) * 1000, error)
    return text


def active_tools(ws: Workspace) -> list[ToolSpec]:
    return [t for t in TOOLS if t.name not in ws.disabled_tools]


def openai_tool_schemas(ws: Workspace) -> list[dict]:
    return [
        {
            "type": "function",
            "function": {"name": t.name, "description": t.description, "parameters": t.args.model_json_schema()},
        }
        for t in active_tools(ws)
    ]
