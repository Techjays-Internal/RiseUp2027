"""The shape of the model's final answer, as Pydantic models.

`validate` in agent.output checks every answer against these before the guardrails run; a
mismatch becomes an AnswerError whose message the model sees in its repair turn.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictFloat,
    StrictInt,
    StringConstraints,
    TypeAdapter,
)

Number = StrictInt | StrictFloat
Text = Annotated[str, StringConstraints(strict=True, strip_whitespace=True, min_length=1)]


class Values(BaseModel):
    """One set of the three scored values."""

    model_config = ConfigDict(extra="allow")

    tmax_c: Number
    tmin_c: Number
    precip_mm: Number


class DayAnswer(BaseModel):
    """The corrected forecast for one day.

    Fields the guardrails overwrite from the tool result (raw, lead_days) are checked for
    shape only.
    """

    model_config = ConfigDict(extra="allow")

    date: Text
    raw: Values
    corrected: Values
    confidence: Literal["low", "medium", "high"]
    reasons: list[Text] = Field(min_length=1)


class SkippedDay(BaseModel):
    """A day the question covered that could not be answered, with why."""

    model_config = ConfigDict(extra="allow")

    date: Text
    reason: Text


class OkAnswer(BaseModel):
    """A corrected forecast for every day the question covers (1 to 5 days)."""

    model_config = ConfigDict(extra="allow")

    status: Literal["ok"]
    days: list[DayAnswer] = Field(min_length=1, max_length=5)
    skipped: list[SkippedDay] = Field(default_factory=list)


class UnsupportedAnswer(BaseModel):
    """A question the agent turns down, with why."""

    model_config = ConfigDict(extra="allow")

    status: Literal["unsupported"]
    reason: Text


Answer = TypeAdapter(Annotated[OkAnswer | UnsupportedAnswer, Field(discriminator="status")])
