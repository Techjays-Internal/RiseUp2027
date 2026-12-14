"""DjangoStore: the agent's Store interface on Postgres, with pgvector for similar days.

Same leakage rules as agent.store.FileStore: a forecast is visible only once issued, an
actual only ACTUAL_LAG_DAYS after its day. Similar-day search filters on those rules in
SQL and orders by L2 distance on the stored day vectors.

One difference, written down in DECISIONS.md: the standardising mean and spread are
computed once at load time over all stored days, while FileStore computes them from the
days known on the asking day. Neighbour outcomes never leak; only the scale does.
"""

from __future__ import annotations

import datetime as dt
import functools
import logging
import time
from collections.abc import Callable

from django.db import OperationalError, connection
from pgvector.django import L2Distance

from agent.analysis import day_vector, standardise
from agent.sources import open_meteo as om
from agent.store import DayRecord, actual_cutoff, is_issued
from weather.models import DailyActual, DayVector, FeatureScale, ForecastSnapshot, Location

log = logging.getLogger(__name__)

RETRY_PAUSE_S = 0.5


def _retry_once[**P, R](read: Callable[P, R]) -> Callable[P, R]:
    """Run a read again once if the database connection failed.

    A dropped connection or a restarted server shows up as an
    OperationalError. The broken connection is closed so that the second
    try opens a fresh one. A second failure propagates.

    Args:
        read: A DjangoStore method that only reads.

    Returns:
        The method, wrapped.
    """

    @functools.wraps(read)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        try:
            return read(*args, **kwargs)
        except OperationalError:
            log.warning("database read %s failed; retrying once", read.__name__, exc_info=True)
            connection.close()
            time.sleep(RETRY_PAUSE_S)
            return read(*args, **kwargs)

    return wrapper


def chennai() -> Location:
    """Return the Chennai Location row, creating it on first use.

    Returns:
        The Location named after `agent.sources.open_meteo.CHENNAI`.
    """
    loc, _ = Location.objects.get_or_create(
        name=om.CHENNAI.name,
        defaults={"latitude": om.CHENNAI.latitude, "longitude": om.CHENNAI.longitude},
    )
    return loc


class DjangoStore:
    """The agent's Store, reading one location's actuals and forecasts from Postgres.

    Args:
        location: The location to read; defaults to Chennai.
    """

    def __init__(self, location: Location | None = None) -> None:
        self.location = location or chennai()

    @_retry_once
    def first_day(self) -> dt.date:
        """Return the earliest target date that has a stored forecast.

        Returns:
            The first forecast target date for this location.

        Raises:
            RuntimeError: If the database holds no forecasts yet (run `load_data`).
        """
        first = (
            ForecastSnapshot.objects.filter(location=self.location).order_by("target_date").first()
        )
        if first is None:
            raise RuntimeError("no forecasts in the database: run `python manage.py load_data`")
        return first.target_date

    @_retry_once
    def forecast(self, day: dt.date, lead: int, as_of: dt.date) -> dict | None:
        """Return the forecast for `day` at `lead`, if it was issued by `as_of`.

        Args:
            day: The target day of the forecast.
            lead: How many days before `day` the forecast was issued.
            as_of: The asking day; forecasts issued after it are hidden.

        Returns:
            The five weather values, or None if not issued yet or not stored.
        """
        return self._forecast(day, lead, as_of)

    def _forecast(self, day: dt.date, lead: int, as_of: dt.date) -> dict | None:
        """`forecast` without the retry, for reads that retry whole."""
        if not is_issued(day, lead, as_of):
            return None
        snap = ForecastSnapshot.objects.filter(
            location=self.location, target_date=day, lead_days=lead
        ).first()
        return snap.values() if snap else None

    @_retry_once
    def history(self, lead: int, as_of: dt.date) -> list[DayRecord]:
        """Return past days with both a forecast at `lead` and an actual known on `as_of`.

        Args:
            lead: The lead time in days of the forecasts to include.
            as_of: The asking day; actuals after the lag cut-off are hidden.

        Returns:
            One DayRecord per qualifying day, oldest first.
        """
        cutoff = actual_cutoff(as_of)
        actuals = {
            a.date: a.values()
            for a in DailyActual.objects.filter(location=self.location, date__lte=cutoff)
        }
        snaps = ForecastSnapshot.objects.filter(
            location=self.location, lead_days=lead, target_date__lte=cutoff
        ).order_by("target_date")
        return [
            DayRecord(s.target_date, actuals[s.target_date], {lead: s.values()})
            for s in snaps
            if s.target_date in actuals
        ]

    def count_known(self, lead: int, as_of: dt.date) -> int:
        """Return how many past days `history` would return for `lead` on `as_of`.

        Args:
            lead: The lead time in days.
            as_of: The asking day.

        Returns:
            The number of days with a known outcome, i.e. the similar-day search space.
        """
        return len(self.history(lead, as_of))

    @_retry_once
    def nearest(
        self, day: dt.date, lead: int, as_of: dt.date, k: int
    ) -> list[tuple[DayRecord, float]]:
        """Find the `k` past days whose forecast looked most like the one for `day`.

        Only days whose actual is known on `as_of` are searched. Distance is L2 on the
        standardised day vectors, computed by pgvector.

        Args:
            day: The target day whose forecast is the query.
            lead: The lead time in days, for both the query and the neighbours.
            as_of: The asking day; later forecasts and actuals are hidden.
            k: The number of neighbours to return.

        Returns:
            Up to `k` (DayRecord, distance) pairs, nearest first; empty if the query
            forecast or the lead's FeatureScale is missing.
        """
        target = self._forecast(day, lead, as_of)
        scale = FeatureScale.objects.filter(lead_days=lead).first()
        if target is None or scale is None:
            return []
        query = standardise(day_vector(target, day), scale.mean, scale.std).tolist()
        cutoff = actual_cutoff(as_of)
        known_dates = DailyActual.objects.filter(location=self.location, date__lte=cutoff).values(
            "date"
        )
        rows = (
            DayVector.objects.filter(
                snapshot__location=self.location,
                snapshot__lead_days=lead,
                snapshot__target_date__lte=cutoff,
                snapshot__target_date__in=known_dates,
            )
            .annotate(distance=L2Distance("embedding", query))
            .select_related("snapshot")
            .order_by("distance")[:k]
        )
        actuals = {
            a.date: a.values()
            for a in DailyActual.objects.filter(
                location=self.location, date__in=[r.snapshot.target_date for r in rows]
            )
        }
        return [
            (
                DayRecord(
                    r.snapshot.target_date,
                    actuals[r.snapshot.target_date],
                    {lead: r.snapshot.values()},
                ),
                r.distance,
            )
            for r in rows
        ]
