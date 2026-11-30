"""Beanie documents for the marketplace: seller catalogs, purchase lists, procurement runs,
agent-to-agent negotiation threads, persisted live events, and orders."""

from datetime import datetime

from beanie import Document, PydanticObjectId
from pydantic import Field
from pymongo import ASCENDING, DESCENDING, IndexModel

from app.schemas.procurement import (
    Decision,
    OrderLine,
    OrderStatus,
    PurchaseLine,
    QuoteLine,
    RunStatus,
    ThreadMessage,
    ThreadStatus,
)
from app.utils.time import utcnow


class CatalogItemDocument(Document):
    """One product a seller sells. `available` = stock - reserved (reserved by placed orders)."""

    seller_id: PydanticObjectId
    product: str
    product_key: str  # normalised name for matching / upserts
    unit: str | None = None
    price: float
    stock: float
    reserved: float = 0
    updated_at: datetime = Field(default_factory=utcnow)

    class Settings:
        name = "catalog_items"
        indexes = [IndexModel([("seller_id", ASCENDING), ("product_key", ASCENDING)], unique=True)]


class PurchaseListDocument(Document):
    user_id: PydanticObjectId
    filename: str
    lines: list[PurchaseLine]
    warnings: list[str] = []
    created_at: datetime = Field(default_factory=utcnow)

    class Settings:
        name = "purchase_lists"
        indexes = [IndexModel([("user_id", 1), ("created_at", DESCENDING)])]


class ProcurementRunDocument(Document):
    buyer_id: PydanticObjectId
    list_id: PydanticObjectId
    list_filename: str
    lines: list[PurchaseLine]
    chat_session_id: PydanticObjectId | None = None
    status: RunStatus = "running"
    seller_ids: list[PydanticObjectId] = []
    decision: Decision | None = None
    order_ids: list[PydanticObjectId] = []
    error: str | None = None
    created_at: datetime = Field(default_factory=utcnow)
    finished_at: datetime | None = None

    class Settings:
        name = "procurement_runs"
        indexes = [IndexModel([("buyer_id", 1), ("created_at", DESCENDING)])]


class NegotiationThreadDocument(Document):
    """One buyer-subagent <-> seller-agent conversation inside a run. Visible to both sides."""

    run_id: PydanticObjectId
    buyer_id: PydanticObjectId
    seller_id: PydanticObjectId
    buyer_name: str
    seller_name: str
    status: ThreadStatus = "open"
    messages: list[ThreadMessage] = []
    quote: list[QuoteLine] = []
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)

    class Settings:
        name = "negotiation_threads"
        indexes = [
            IndexModel([("run_id", 1)]),
            IndexModel([("seller_id", 1), ("created_at", DESCENDING)]),
        ]


class ProcurementEventDocument(Document):
    """Every live event, persisted so a page opened late (or reconnecting) can replay them."""

    run_id: PydanticObjectId
    seq: int
    at: datetime = Field(default_factory=utcnow)
    type: str
    thread_id: PydanticObjectId | None = None
    data: dict = {}

    class Settings:
        name = "procurement_events"
        indexes = [IndexModel([("run_id", 1), ("seq", 1)], unique=True)]


class OrderDocument(Document):
    run_id: PydanticObjectId | None = None
    buyer_id: PydanticObjectId
    seller_id: PydanticObjectId
    buyer_name: str
    seller_name: str
    lines: list[OrderLine]
    total: float
    status: OrderStatus = "placed"
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)

    class Settings:
        name = "orders"
        indexes = [
            IndexModel([("buyer_id", 1), ("created_at", DESCENDING)]),
            IndexModel([("seller_id", 1), ("created_at", DESCENDING)]),
        ]
