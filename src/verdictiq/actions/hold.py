"""Payment-hold proposal and the append-only hold register (JSONL). Nothing here approves anything."""
from __future__ import annotations

import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError

from ..config import HOLDS_DIR
from ..rules.normalize import company, invoice_no


class HoldLine(BaseModel):
    line_id: str
    billed_rate: float
    allowed_rate: float
    quantity: float
    difference: float
    clause: str | None = None
    doc_id: str


class HoldProposal(BaseModel):
    run_id: str
    case_id: str
    invoice_number: str
    vendor: str
    contract_number: str
    invoice_total: float
    disputed_amount: float
    currency: str
    lines: list[HoldLine] = Field(default_factory=list)
    next_step: str
    reason: str
    proposed_at: str


class HoldRecord(BaseModel):
    proposal: HoldProposal
    decision: Literal["held", "rejected"]
    by: str
    reason: str
    decided_at: str


class RegisterCorrupt(Exception):
    """A register line could not be parsed; the message names the 1-based line number."""


class ActionRefused(Exception):
    """An action was refused (unknown run, not awaiting approval, missing reason, duplicate hold)."""


class Register:
    def __init__(self, path: Path = HOLDS_DIR / "register.jsonl") -> None:
        self.path = Path(path)

    def records(self) -> list[HoldRecord]:
        if not self.path.exists():
            return []
        out: list[HoldRecord] = []
        for n, raw in enumerate(self.path.read_bytes().split(b"\n"), start=1):
            try:
                line = raw.decode("utf-8")
                if not line.strip():
                    continue
                out.append(HoldRecord.model_validate_json(line))
            except (ValidationError, ValueError) as exc:  # UnicodeDecodeError is a ValueError
                raise RegisterCorrupt(f"register {self.path} is corrupt at line {n}: {str(exc)[:120]}") from exc
        return out

    def find_held(self, vendor: str, invoice_number: str) -> HoldRecord | None:
        v, i = company(vendor), invoice_no(invoice_number)
        for rec in self.records():
            p = rec.proposal
            if rec.decision == "held" and company(p.vendor) == v and invoice_no(p.invoice_number) == i:
                return rec
        return None

    def check_writable(self) -> None:
        """Raise ActionRefused unless the register folder can be created and the file opened for append."""
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8"):
                pass
        except OSError as exc:
            raise ActionRefused(f"register {self.path} cannot be written ({exc.strerror or exc}); "
                                f"the run is still awaiting approval") from exc

    def append(self, rec: HoldRecord) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(rec.model_dump_json() + "\n")


def _num(x: Any) -> float | None:
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) else None


def build_proposal(state: dict, run_id: str) -> HoldProposal:
    """One HoldLine per overcharged line. Only structured fields are copied; no Evidence.text."""
    from ..graph import template_explanation  # local import: graph imports this module
    from ..recommend import recommend

    bundle = state["bundle"]
    inv = bundle.invoice
    contract = state.get("contract")
    inv_by_key = {(i.rule_id, i.line_id): i for i in state.get("investigations", [])}
    inv_lines = {ln.line_id: ln for ln in inv.lines}

    best: dict[str, tuple[float, Any]] = {}  # line_id -> (difference, rule result)
    for r in state.get("rule_results", []):
        if r.status != "fail" or r.template != "compare" or r.line_id is None:
            continue
        i = inv_by_key.get((r.rule_id, r.line_id))
        if i is not None and i.resolution != "unexplained":
            continue
        diff = i.remaining_overcharge if i is not None else (r.difference or 0.0)
        if not math.isfinite(diff) or diff <= 0:
            continue
        prev = best.get(r.line_id)
        # R1 (base rate) and R8 (rate in force) can fail on the same line with the same remaining difference;
        # on a tie prefer R8 so allowed_rate / clause are the in-force rate and its amendment.
        if prev is None or diff > prev[0] + 1e-9 or (abs(diff - prev[0]) <= 1e-9 and r.rule_id == "R8"):
            best[r.line_id] = (diff, r)

    lines: list[HoldLine] = []
    for line_id, (diff, r) in best.items():
        il = inv_lines.get(line_id)
        billed = _num(r.actual)
        if billed is None and il is not None:
            billed = il.rate
        allowed = _num(r.expected)
        if allowed is None and contract is not None and il is not None:
            allowed = next((rl.rate for rl in contract.rates if rl.lane == il.lane and rl.service == il.service), None)
        ev = next((e for e in r.evidence if e.line_id is None and e.doc_id != inv.doc_id), None)
        lines.append(HoldLine(
            line_id=line_id, billed_rate=billed or 0.0, allowed_rate=allowed or 0.0,
            quantity=il.quantity if il else 0.0, difference=round(diff, 2),
            clause=ev.clause if ev else None, doc_id=ev.doc_id if ev else inv.doc_id))

    disputed = round(sum(ln.difference for ln in lines), 2)
    return HoldProposal(
        run_id=run_id, case_id=state["case_id"], invoice_number=inv.invoice_number, vendor=inv.vendor,
        contract_number=(contract.contract_number if contract else inv.contract_number) or "",
        invoice_total=inv.total, disputed_amount=disputed, currency=inv.currency, lines=lines,
        next_step=recommend(state).text,  # the Task 8 hold_payment text, one source of truth
        reason=template_explanation(state),
        proposed_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
