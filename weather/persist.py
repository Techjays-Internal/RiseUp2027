"""Writes to the database. Called only by the management commands and the API, which you run."""

from __future__ import annotations

import datetime as dt
import json
import logging
from typing import TYPE_CHECKING

import numpy as np
from django.db import transaction

from agent.analysis import day_vector, mean_std, standardise
from agent.dataset import VARS
from agent.store import issued_on
from weather.models import (
    AgentRun,
    DailyActual,
    DayVector,
    FeatureScale,
    ForecastSnapshot,
    Location,
)
from weather.usage_models import save_calls

if TYPE_CHECKING:
    from agent.core import AgentResult


log = logging.getLogger(__name__)


def upsert_actuals(loc: Location, rows: dict[str, dict]) -> int:
    """Insert or update one DailyActual per day; days missing any variable are skipped.

    Args:
        loc: The location the actuals belong to.
        rows: Observed values keyed by ISO date, each a dict of variable name to value.

    Returns:
        The number of days written.
    """
    n = 0
    for day, values in rows.items():
        if any(values.get(v) is None for v in VARS):
            continue
        DailyActual.objects.update_or_create(
            location=loc, date=dt.date.fromisoformat(day), defaults={v: values[v] for v in VARS}
        )
        n += 1
    log.info("saved %d actual days for %s", n, loc.name)
    return n


def upsert_forecasts(
    loc: Location, by_lead: dict[int, dict[str, dict]], source: str = "open-meteo-previous-runs"
) -> int:
    """Insert or update one ForecastSnapshot per lead and target day.

    Days missing any variable are skipped. `issued_on` is set to the target day minus the lead.

    Args:
        loc: The location the forecasts belong to.
        by_lead: Forecast values by lead in days, then by ISO target date, then by variable.
        source: Where the forecasts came from, stored on each row.

    Returns:
        The number of forecast rows written.
    """
    n = 0
    for lead, rows in by_lead.items():
        for day, values in rows.items():
            if any(values.get(v) is None for v in VARS):
                continue
            target = dt.date.fromisoformat(day)
            ForecastSnapshot.objects.update_or_create(
                location=loc,
                target_date=target,
                lead_days=lead,
                defaults={
                    **{v: values[v] for v in VARS},
                    "issued_on": issued_on(target, lead),
                    "source": source,
                },
            )
            n += 1
    log.info("saved %d forecasts for %s", n, loc.name)
    return n


@transaction.atomic
def rebuild_vectors(loc: Location) -> dict[int, int]:
    """Recompute the scale per lead and every day vector.

    Runs in one transaction, so a failure leaves the old scales and vectors in place.

    Args:
        loc: The location whose forecast snapshots are re-vectorised.

    Returns:
        The number of day vectors written, keyed by lead in days.
    """
    counts = {}
    for lead in sorted(
        set(ForecastSnapshot.objects.filter(location=loc).values_list("lead_days", flat=True))
    ):
        snaps = list(ForecastSnapshot.objects.filter(location=loc, lead_days=lead))
        matrix = np.array([day_vector(s.values(), s.target_date) for s in snaps])
        mean, std = mean_std(matrix)
        FeatureScale.objects.update_or_create(
            lead_days=lead,
            defaults={"mean": mean.tolist(), "std": std.tolist(), "n_days": len(snaps)},
        )
        DayVector.objects.filter(snapshot__in=snaps).delete()
        DayVector.objects.bulk_create(
            [
                DayVector(snapshot=s, embedding=row.tolist())
                for s, row in zip(snaps, standardise(matrix, mean, std), strict=True)
            ]
        )
        counts[lead] = len(snaps)
    log.info("rebuilt day vectors per lead: %s", counts)
    return counts


def save_run(result: AgentResult) -> AgentRun:
    """Store one agent run, with its JSONL trace file read into the row.

    Args:
        result: The finished run returned by `agent.graph.run` or `agent.raw_loop.run`.

    Returns:
        The saved AgentRun row.
    """
    trace = []
    if result.trace_path:
        with open(result.trace_path, encoding="utf-8") as fh:
            trace = [json.loads(line) for line in fh]
    log.info("saving run %s (%d trace events)", result.run_id, len(trace))
    run = AgentRun.objects.create(
        run_id=result.run_id,
        question=result.question,
        as_of=result.as_of,
        engine=result.engine,
        model=result.model,
        answer=result.answer,
        guardrail_notes=result.guardrail_notes,
        error=result.error or "",
        totals=result.totals,
        trace=trace,
    )
    save_calls(result.llm_calls)  # one LlmCall per model call; a failure is only logged
    return run
