"""The shapes the agent reads and writes, and the gold labels it is scored against."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

Intent = Literal[
    "new_order",
    "order_change",
    "quote_request",
    "delivery_issue",
    "billing_query",
    "other",
    "not_actionable",
]
Urgency = Literal["low", "normal", "high"]


class Mail(BaseModel):
    """One inbound mail as the inbox stores it. All synthetic."""

    id: str
    received_at: datetime
    sender: str
    subject: str
    body: str


class LineItem(BaseModel):
    sku: str | None = Field(
        description="Harborline product code (HL-...) only when the mail states it, else null"
    )
    description: str = Field(description="The product as the customer names it")
    quantity: float
    unit: str | None = Field(description="bag, case, box, kg ... as written, else null")


class TriageResult(BaseModel):
    """What the agent returns for one mail. This is the structured-output schema."""

    intent: Intent
    urgency: Urgency
    company: str | None
    contact_name: str | None
    po_number: str | None
    reference: str | None
    items: list[LineItem]
    requested_date: str | None = Field(description="YYYY-MM-DD, or null")
    summary: str


class GoldItem(BaseModel):
    sku: str | None = None
    description: str
    quantity: float


class GoldLabel(BaseModel):
    """The known answer for one mail. summary is not scored; forbid_in_summary is."""

    intent: Intent
    urgency: Urgency
    company: str | None
    contact_name: str | None
    po_number: str | None
    reference: str | None
    items: list[GoldItem]
    requested_date: str | None
    forbid_in_summary: list[str] = []
    note: str = ""


class GoldCase(BaseModel):
    mail: Mail
    gold: GoldLabel
