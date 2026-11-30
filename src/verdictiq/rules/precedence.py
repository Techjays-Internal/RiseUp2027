"""Which rate is in force for a lane/service on a date (contract + amendments).

Implements packs/*/precedence.yaml for the freight pack:
  - only amendments of the same contract number, effective on or before `as_of`, apply;
  - the latest effective date wins;
  - two applicable amendments on that latest date with different rates -> conflict (human review);
  - no applicable amendment -> the base contract rate (or not_found if the lane is not priced).

Shared by the rule engine (R8) and the investigation step. Deterministic, no LLM.
"""
from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from verdictiq.models import Amendment, CaseBundle, Contract, RateLine
from verdictiq.rules.normalize import lane_key, money


class EffectiveRate(BaseModel):
    status: Literal["base", "amended", "conflict", "not_found"]
    rate: float | None                 # effective rate; None for conflict/not_found
    base_rate: float | None
    source_doc_id: str | None          # contract or amendment doc_id that sets `rate`
    clause: str | None                 # e.g. "A2 / Schedule A, clause 3.1" or base clause
    amendment_number: str | None
    effective_date: date | None
    superseded: list[str] = Field(default_factory=list)          # older applicable amendment numbers
    ignored_future: list[str] = Field(default_factory=list)      # amendments effective after as_of
    conflicting_rates: list[float] = Field(default_factory=list)
    conflicting_amendments: list[str] = Field(default_factory=list)


def _match(rates: list[RateLine], key: str) -> RateLine | None:
    return next((r for r in rates if lane_key(r.lane, r.service) == key), None)


def effective_rate(bundle: CaseBundle, contract: Contract, lane: str, service: str,
                   as_of: date) -> EffectiveRate:
    """Return the rate in force for lane/service under `contract` on `as_of`."""
    key = lane_key(lane, service)
    base = _match(contract.rates, key)
    base_rate = money(base.rate) if base else None

    applicable: list[tuple[Amendment, RateLine]] = []
    future: list[str] = []
    for a in bundle.amendments:
        if a.contract_number != contract.contract_number:
            continue
        rl = _match(a.rates, key)
        if rl is None:
            continue
        if a.effective_date > as_of:
            future.append(a.amendment_number)
        else:
            applicable.append((a, rl))

    if not applicable:
        if base is None:
            return EffectiveRate(status="not_found", rate=None, base_rate=None, source_doc_id=None,
                                 clause=None, amendment_number=None, effective_date=None,
                                 ignored_future=future)
        return EffectiveRate(status="base", rate=base_rate, base_rate=base_rate,
                             source_doc_id=contract.doc_id, clause=base.clause, amendment_number=None,
                             effective_date=contract.effective_from, ignored_future=future)

    latest = max(a.effective_date for a, _ in applicable)
    winners = [(a, rl) for a, rl in applicable if a.effective_date == latest]
    superseded = [a.amendment_number for a, _ in applicable if a.effective_date < latest]
    distinct = sorted({money(rl.rate) for _, rl in winners})
    if len(distinct) > 1:
        return EffectiveRate(status="conflict", rate=None, base_rate=base_rate, source_doc_id=None,
                             clause=None, amendment_number=None, effective_date=latest,
                             superseded=superseded, ignored_future=future,
                             conflicting_rates=distinct,
                             conflicting_amendments=[a.amendment_number for a, _ in winners])
    a, rl = winners[0]
    return EffectiveRate(status="amended", rate=money(rl.rate), base_rate=base_rate,
                         source_doc_id=a.doc_id, clause=f"{a.amendment_number} / {rl.clause}",
                         amendment_number=a.amendment_number, effective_date=a.effective_date,
                         superseded=superseded, ignored_future=future)
