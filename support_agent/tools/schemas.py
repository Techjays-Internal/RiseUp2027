"""Argument schemas for the shared tools. Validated before any tool runs (SubAPI does not check them).
Skills define their own schemas next to their tools."""

from __future__ import annotations

from pydantic import BaseModel, Field

ORDER_ID = r"^[A-Za-z]\d{4}$"


class VerifyArgs(BaseModel):
    email: str = Field(description="Customer's email address")
    phone_last4: str = Field(pattern=r"^\d{4}$", description="Last 4 digits of the customer's phone number")


class OrderArgs(BaseModel):
    order_id: str = Field(pattern=ORDER_ID, description="Order ID, e.g. A1001")


class EscalateArgs(BaseModel):
    topic: str = Field(min_length=2, max_length=80,
                       description="Short topic, e.g. 'parcel never arrived', 'update phone number'")
    summary: str = Field(min_length=5, max_length=500,
                         description="What the customer needs and what you already checked, for the human")
    order_id: str | None = Field(default=None, pattern=ORDER_ID,
                                 description="The order this is about, if any (customer must be verified)")
