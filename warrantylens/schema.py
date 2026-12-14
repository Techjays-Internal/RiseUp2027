"""The structured decision the agent must return."""
from typing import Literal

from pydantic import BaseModel, Field, model_validator

REASONS = {
    "RECOVER": {"COVERED_IN_WINDOW"},
    "NO_RECOVERY": {"OUTSIDE_WARRANTY_WINDOW", "NOT_SUPPLIER_FAULT", "DUPLICATE_CLAIM", "IN_HOUSE_PART"},
    "NEEDS_INFO": {"PART_NOT_IDENTIFIED", "NO_CONTRACT", "CLAIM_NOT_FOUND", "TOOL_UNAVAILABLE"},
}


class Decision(BaseModel):
    claim_id: str
    decision: Literal["RECOVER", "NO_RECOVERY", "NEEDS_INFO"]
    reason_code: Literal[
        "COVERED_IN_WINDOW", "OUTSIDE_WARRANTY_WINDOW", "NOT_SUPPLIER_FAULT", "DUPLICATE_CLAIM",
        "IN_HOUSE_PART", "PART_NOT_IDENTIFIED", "NO_CONTRACT", "CLAIM_NOT_FOUND", "TOOL_UNAVAILABLE",
    ]
    part_number: str | None = Field(description="Failed part number, or null if not identified")
    supplier: str | None = Field(description="Supplier name exactly as returned by a tool, or null")
    amount: int | None = Field(description="amount_owed from check_supplier_contract; only for RECOVER, else null")
    explanation: str = Field(description="One or two sentences citing the tool results that decided it")

    @model_validator(mode="after")
    def _consistent(self):
        if self.reason_code not in REASONS[self.decision]:
            raise ValueError(f"reason_code {self.reason_code} is not valid for decision {self.decision}")
        if (self.decision == "RECOVER") != (self.amount is not None):
            raise ValueError("amount must be set for RECOVER and null otherwise")
        return self
