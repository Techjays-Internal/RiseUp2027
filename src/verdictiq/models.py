"""Domain models. Case JSON files are plain dumps of these models (see adapters/facts_json.py)."""
from __future__ import annotations

from datetime import date
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field


class Source(BaseModel):
    """Where a value came from in an (already extracted) document."""
    doc_id: str
    page: int = 1
    field: str
    raw_text: str | None = None


class Fact(BaseModel):
    name: str
    value: Any
    source: Source


class Document(BaseModel):
    doc_id: str
    doc_type: Literal["contract", "amendment", "credit_note", "invoice", "ledger"]
    links_to: list[str] = Field(default_factory=list)  # doc_ids this document references


class RateLine(BaseModel):
    line_id: str
    lane: str                      # e.g. "CHENNAI-ROTTERDAM"
    service: str                   # e.g. "40HC"
    rate: float
    currency: str = "USD"
    unit: str = "container"
    clause: str                    # e.g. "Schedule A, clause 3.1"
    page: int = 1


class Contract(BaseModel):
    doc_id: str
    contract_number: str
    vendor: str
    buyer: str
    effective_from: date
    effective_to: date
    currency: str = "USD"
    rates: list[RateLine]


class Amendment(BaseModel):
    doc_id: str
    contract_number: str
    amendment_number: str
    effective_date: date
    rates: list[RateLine]
    note: str = ""


class CreditNote(BaseModel):
    doc_id: str
    credit_note_number: str
    vendor: str
    contract_number: str
    invoice_number: str            # invoice it credits
    line_id: str | None = None     # invoice line it credits, if specific
    amount: float
    reason: str
    issue_date: date


class InvoiceLine(BaseModel):
    line_id: str
    lane: str
    service: str
    quantity: float
    rate: float
    amount: float
    description: str = ""
    page: int = 1


class Invoice(BaseModel):
    doc_id: str
    invoice_number: str
    vendor: str
    buyer: str
    invoice_date: date
    contract_number: str | None = None
    currency: str = "USD"
    lines: list[InvoiceLine]
    tax: float = 0.0
    total: float
    notes: str = ""


class LedgerEntry(BaseModel):
    """An invoice already processed earlier (used by the uniqueness rule)."""
    vendor: str
    invoice_number: str
    invoice_date: date


class CaseBundle(BaseModel):
    """Everything loaded for one case. Contracts may include other vendors' contracts."""
    case_id: str
    invoice: Invoice
    contracts: list[Contract] = Field(default_factory=list)
    amendments: list[Amendment] = Field(default_factory=list)
    credit_notes: list[CreditNote] = Field(default_factory=list)
    ledger: list[LedgerEntry] = Field(default_factory=list)


class Evidence(BaseModel):
    doc_id: str
    clause: str | None = None      # contract clause / amendment number
    line_id: str | None = None     # invoice line
    field: str | None = None
    text: str                      # human-readable quote or value


class RuleResult(BaseModel):
    rule_id: str
    template: str
    description: str
    status: Literal["pass", "fail", "cannot_check", "needs_review"]
    expected: Any = None
    actual: Any = None
    difference: float | None = None
    line_id: str | None = None
    calculation: str = ""
    evidence: list[Evidence] = Field(default_factory=list)
    investigable: bool = False

    @property
    def passed(self) -> bool:
        return self.status == "pass"


class Rule(BaseModel):
    """One confirmed rule from a pack's rules.yaml."""
    id: str
    template: str
    description: str
    source_text: str
    params: dict[str, Any] = Field(default_factory=dict)
    investigable: bool = False
    enabled: bool = True


class InvestigationStep(BaseModel):
    step: int
    rule_id: str
    line_id: str | None = None
    action: str
    args: dict[str, Any] = Field(default_factory=dict)
    reason: str = ""
    observation: str = ""
    outcome: Literal["explained", "not_explained", "conflict", "concluded", "error"] = "not_explained"
    evidence: list[Evidence] = Field(default_factory=list)
    untrusted: list[str] = Field(default_factory=list)  # free text from documents; never fed to the model as instructions


class Verdict(str, Enum):
    PASS = "PASS"
    PASS_EXPLAINED = "PASS_EXPLAINED"
    MISMATCH = "MISMATCH"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    CANNOT_CHECK = "CANNOT_CHECK"


RecommendationKind = Literal["ok_to_pay", "hold_payment", "duplicate", "corrected_invoice",
                             "confirm_contract", "review", "cannot_check"]


class Expected(BaseModel):
    """Contents of a case's expected.json."""
    verdict: Verdict
    failed_rules: list[str] = Field(default_factory=list)
    cause: str
    expected_overcharge: float = 0.0
    expected_recommendation_kind: RecommendationKind | None = None
    expected_action: Literal["payment_hold"] | None = None
