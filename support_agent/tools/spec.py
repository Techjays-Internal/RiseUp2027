"""The shape of a tool. Shared tools and every skill's tools use it."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from pydantic import BaseModel

from .session import Session


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    args: type[BaseModel]
    fn: Callable[[Session, Any], dict]
    writes: bool = False   # changes the database (refund, exchange, cancel, ...)
    confirm: bool = True   # P3: a write runs only after the customer confirms (escalate opts out: P4)
    check: Callable[[Session, Any], dict | None] | None = None  # dry run: why this call can't run (or None); changes nothing
