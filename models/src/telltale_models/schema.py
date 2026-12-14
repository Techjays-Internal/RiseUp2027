"""Request/response models for ``core/api/decide.yaml``."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class DecideExtra(BaseModel):
    model_config = ConfigDict(extra="forbid")
    prior_user_message: str | None = None
    prior_action: str | None = None
    source_type: str | None = None
    # H01 (D-19), additive: stable rule ids that fired on this item. Models exported with
    # ``inputs.rule_hits`` read them; older models ignore them.
    rule_hits: list[str] | None = None


class DecideRequest(BaseModel):
    """``question`` is a plain string so unknown questions get a 400 listing valid ones."""

    model_config = ConfigDict(extra="forbid")
    question: str
    context: str
    extra: DecideExtra | None = None

    def extra_dict(self) -> dict[str, Any]:
        return self.extra.model_dump(exclude_none=True) if self.extra else {}


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str
    probability: float = Field(ge=0.0, le=1.0)
    labels: dict[str, float]
    model_version: str
    fallback: bool
    latency_ms: float | None = Field(default=None, ge=0.0)
    chunks: int | None = Field(default=None, ge=1)

    def to_json(self) -> dict[str, Any]:
        return self.model_dump(exclude_none=True)
