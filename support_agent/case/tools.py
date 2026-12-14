"""The two case-mode tools: open_case (read the case file) and act (carry out one of its options)."""

from __future__ import annotations

from pydantic import Field, field_validator

from ..tools.schemas import OrderArgs
from ..tools.session import Session
from ..tools.spec import ToolSpec
from . import builder  # used at call time only: the builder and the tool registry import each other


class OpenCaseArgs(OrderArgs):
    pass


class ActArgs(OrderArgs):
    action_id: str = Field(min_length=3, max_length=80,
                           description="The id of one option from the order's case file, copied exactly, "
                                       "e.g. 'returns.exchange.defective'")
    new_address: str | None = Field(default=None, max_length=200,
                                    description="Only for options that require new_address: the full new "
                                                "delivery address including the 6-digit PIN code")
    note: str = Field(default="", max_length=500,
                      description="Short note for the case record: the customer's reason, and details such "
                                  "as a size they asked for. For options that require note: your summary "
                                  "of what was checked and what it showed, for the person who reviews it")

    @field_validator("order_id")
    @classmethod
    def _upper(cls, v: str) -> str:
        return v.upper()  # so 'a1001' and 'A1001' are the same prepared action (P3)


def _open_case(s: Session, a: OpenCaseArgs) -> dict:
    return builder.open_case(s, a)


def _act(s: Session, a: ActArgs) -> dict:
    return builder.act(s, a)


def _check_act(s: Session, a: ActArgs) -> dict | None:
    return builder.check_act(s, a)


TOOLS = (
    ToolSpec("open_case", "Open the case file for one of the verified customer's orders: the order's facts, "
             "every action the policy allows right now (options), what is not allowed and why, and handling "
             "notes. Read-only. Call it before discussing or acting on an order.",
             OpenCaseArgs, _open_case),
    ToolSpec("act", "Carry out one option from the order's case file. Works in two steps: the first call only "
             "prepares the action and changes nothing; the same call after the customer confirms carries it out.",
             ActArgs, _act, writes=True),
)
CASE_NAMES = ["verify_customer", "open_case", "get_evidence", "act", "escalate"]  # everything the model may call in case mode

# Checked before a write is prepared, so the agent never offers something that could not run.
PREPARE_CHECKS = {"act": _check_act}
