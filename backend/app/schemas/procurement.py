"""Schemas for the marketplace: seller catalogs, purchase lists, procurement runs,
agent-to-agent negotiation threads, live events and orders."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

# ---- seller catalog --------------------------------------------------------------------


class CatalogItem(BaseModel):
    id: str
    product: str
    unit: str | None = None
    price: float
    stock: float
    reserved: float = 0
    available: float
    updated_at: datetime


class CatalogSummary(BaseModel):
    seller_name: str | None = None
    item_count: int
    items: list[CatalogItem]
    updated_at: datetime | None = None


class CatalogUploadResult(BaseModel):
    added: int
    updated: int
    removed: int
    warnings: list[str] = []
    catalog: CatalogSummary


# ---- purchase lists ---------------------------------------------------------------------


class PurchaseLine(BaseModel):
    item: str
    quantity: float = Field(gt=0)
    unit: str | None = None
    notes: str | None = None


class PurchaseList(BaseModel):
    id: str
    filename: str
    lines: list[PurchaseLine]
    warnings: list[str] = []
    created_at: datetime


# ---- negotiation (agent-to-agent) ----------------------------------------------------------

ThreadStatus = Literal["open", "quoted", "no_match", "failed"]
Speaker = Literal["buyer_agent", "seller_agent", "system"]


class ThreadMessage(BaseModel):
    at: datetime
    speaker: Speaker
    content: str


class QuoteLine(BaseModel):
    request_item: str  # what the buyer asked for
    product: str  # what the seller offers (catalog name)
    unit: str | None = None
    unit_price: float
    quantity: float  # quoted quantity (<= requested, <= available)
    catalog_item_id: str


class NegotiationThread(BaseModel):
    id: str
    run_id: str
    buyer_name: str
    seller_name: str
    status: ThreadStatus
    messages: list[ThreadMessage]
    quote: list[QuoteLine] = []
    created_at: datetime
    updated_at: datetime
    viewer_role: Literal["buyer", "seller"] = "buyer"


# ---- decision & orders -----------------------------------------------------------------------

OrderStatus = Literal["placed", "confirmed", "shipped", "rejected"]


class DecisionLine(BaseModel):
    item: str
    quantity: float
    seller_id: str
    seller_name: str
    product: str
    catalog_item_id: str
    unit: str | None = None
    unit_price: float
    line_total: float
    alternatives: list[dict] = []  # other sellers' prices for comparison


class Decision(BaseModel):
    lines: list[DecisionLine] = []
    unfilled: list[dict] = []  # [{item, quantity_missing, reason}]
    total: float = 0
    baseline_total: float | None = None  # same quantities at the average quoted price
    savings: float | None = None
    rationale: str | None = None


class OrderLine(BaseModel):
    catalog_item_id: str
    product: str
    unit: str | None = None
    quantity: float
    unit_price: float
    line_total: float


class Order(BaseModel):
    id: str
    run_id: str | None = None
    buyer_name: str
    seller_name: str
    lines: list[OrderLine]
    total: float
    status: OrderStatus
    created_at: datetime
    updated_at: datetime
    viewer_role: Literal["buyer", "seller"] = "buyer"


class OrderAction(BaseModel):
    action: Literal["confirm", "ship", "reject"]


# ---- procurement runs ----------------------------------------------------------------------

RunStatus = Literal["running", "completed", "failed"]


class ProcurementEvent(BaseModel):
    seq: int
    at: datetime
    type: str  # run_started, sellers_found, subagent_spawned, message, quote, thread_closed, decision, order_placed, run_completed, run_failed
    thread_id: str | None = None
    data: dict = {}


class RunThreadSummary(BaseModel):
    id: str
    seller_name: str
    status: ThreadStatus
    quoted_items: int
    message_count: int


class ProcurementRun(BaseModel):
    id: str
    status: RunStatus
    list_id: str
    list_filename: str
    lines: list[PurchaseLine]
    seller_count: int = 0
    threads: list[RunThreadSummary] = []
    decision: Decision | None = None
    orders: list[Order] = []
    error: str | None = None
    created_at: datetime
    finished_at: datetime | None = None


class ProcurementRunListItem(BaseModel):
    id: str
    status: RunStatus
    list_filename: str
    item_count: int
    total: float | None = None
    savings: float | None = None
    created_at: datetime


class StartRun(BaseModel):
    list_id: str
    chat_session_id: str | None = None
