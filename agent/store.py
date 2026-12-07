"""Where the agent's tools read data from.

Every read takes an `as_of` date: the day the question is asked. The store hides what
was not known on that day, so a back-test on a past date cannot peek at the answer:

- an actual value for day D is known only from D + ACTUAL_LAG_DAYS (ERA5 arrives late);
- a forecast for day D at lead L was issued on D - L, so it is known only if D - L <= as_of.

Two stores share this interface:

- FileStore reads data/chennai_daily.csv (no database needed; used by tests and evals).
- weather.store.DjangoStore reads Postgres and finds similar days with pgvector.
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from agent.dataset import DEFAULT_PATH, LEADS, VARS

ACTUAL_LAG_DAYS = int(os.environ.get("ACTUAL_LAG_DAYS", "5"))
LIVE_DIR = DEFAULT_PATH.parent / "live"
MAX_LEAD = max(LEADS)


@dataclass
class DayRecord:
    """Everything stored for one day.

    Attributes:
        date: The day.
        actual: Observed values by variable, or None when any value is missing.
        forecasts: Forecast values by lead time, then by variable; a lead with a missing
            value is left out.
    """

    date: dt.date
    actual: dict[str, float] | None
    forecasts: dict[int, dict[str, float]] = field(default_factory=dict)


class Store(Protocol):
    """The reads the tools need; every read hides what was not known on `as_of`."""

    def forecast(self, day: dt.date, lead: int, as_of: dt.date) -> dict[str, float] | None:
        """The forecast for `day` at `lead`, if it had been issued by `as_of`.

        Args:
            day: The day being forecast.
            lead: Lead time in days.
            as_of: The asking day.

        Returns:
            Forecast values by variable, or None when not issued yet or not stored.
        """
        ...

    def history(self, lead: int, as_of: dt.date) -> list[DayRecord]:
        """Days whose actual was known on `as_of` and that have a forecast at `lead`.

        Args:
            lead: Lead time in days.
            as_of: The asking day.

        Returns:
            The matching days, oldest first.
        """
        ...

    def first_day(self) -> dt.date:
        """The first day the store has data for."""
        ...


def _num(value: str | None) -> float | None:
    """A CSV cell as a float, or None when it is empty."""
    return None if value in ("", None) else float(value)


def actual_cutoff(as_of: dt.date) -> dt.date:
    """The last day whose actual value was available on `as_of`.

    Args:
        as_of: The asking day.

    Returns:
        `as_of` minus ACTUAL_LAG_DAYS; actuals of this day and earlier are known.
    """
    return as_of - dt.timedelta(days=ACTUAL_LAG_DAYS)


def known_actual(day: dt.date, as_of: dt.date) -> bool:
    """Whether the actual value for `day` was available on `as_of`.

    Args:
        day: The day whose actual is wanted.
        as_of: The asking day.

    Returns:
        True when `day` is at least ACTUAL_LAG_DAYS before `as_of`.
    """
    return day <= actual_cutoff(as_of)


def issued_on(day: dt.date, lead: int) -> dt.date:
    """The day the forecast for `day` at `lead` was issued.

    Args:
        day: The day being forecast.
        lead: Lead time in days.

    Returns:
        `day` minus `lead` days.
    """
    return day - dt.timedelta(days=lead)


def is_issued(day: dt.date, lead: int, as_of: dt.date) -> bool:
    """Whether the forecast for `day` at `lead` had been issued by `as_of`.

    Args:
        day: The day being forecast.
        lead: Lead time in days.
        as_of: The asking day.

    Returns:
        True when the issue day is `as_of` or earlier.
    """
    return issued_on(day, lead) <= as_of


def _live_path(live_dir: Path, issued: dt.date) -> Path:
    """The file that holds the live forecast issued on `issued` (YYYY-MM-DD.json)."""
    return live_dir / f"{issued.isoformat()}.json"


class FileStore:
    """Reads the CSV built by agent.dataset, plus saved live forecasts in data/live/.

    Args:
        path: The dataset CSV.
        live_dir: Folder of saved live forecasts, one JSON file per issue day.

    Raises:
        FileNotFoundError: The CSV does not exist yet.
    """

    def __init__(self, path: Path = DEFAULT_PATH, live_dir: Path = LIVE_DIR) -> None:
        if not path.exists():
            raise FileNotFoundError(f"{path} not found: run `python -m agent.dataset` first")
        self.records: dict[dt.date, DayRecord] = {}
        with path.open(encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                day = dt.date.fromisoformat(row["date"])
                actual = {v: _num(row[f"actual_{v}"]) for v in VARS}
                rec = DayRecord(day, actual if None not in actual.values() else None)
                for lead in LEADS:
                    f = {v: _num(row[f"f{lead}_{v}"]) for v in VARS}
                    if None not in f.values():
                        rec.forecasts[lead] = f
                self.records[day] = rec
        self.live_dir = live_dir

    def first_day(self) -> dt.date:
        """The first day in the CSV.

        Returns:
            The earliest date.
        """
        return min(self.records)

    def _live(self, issued: dt.date) -> dict[str, dict] | None:
        """The live forecast saved on `issued`, keyed by day, or None if none was saved."""
        path = _live_path(self.live_dir, issued)
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
        return None

    def forecast(self, day: dt.date, lead: int, as_of: dt.date) -> dict[str, float] | None:
        """The forecast for `day` at `lead`, from the CSV or else a saved live forecast.

        Args:
            day: The day being forecast.
            lead: Lead time in days.
            as_of: The asking day; a forecast issued after it is hidden.

        Returns:
            Forecast values by variable, or None when not issued yet or not stored.
        """
        if not is_issued(day, lead, as_of):
            return None  # not issued yet on the asking day
        rec = self.records.get(day)
        if rec and lead in rec.forecasts:
            return rec.forecasts[lead]
        live = self._live(
            issued_on(day, lead)
        )  # snapshot saved by the daily sync on the day it was issued
        if live and day.isoformat() in live:
            return live[day.isoformat()]
        return None

    def history(self, lead: int, as_of: dt.date) -> list[DayRecord]:
        """Days whose actual was known on `as_of` and that have a forecast at `lead`.

        Args:
            lead: Lead time in days.
            as_of: The asking day.

        Returns:
            The matching days, oldest first.
        """
        out = []
        for day in sorted(self.records):
            rec = self.records[day]
            if rec.actual and lead in rec.forecasts and known_actual(day, as_of):
                out.append(rec)
        return out

    def actual(self, day: dt.date) -> dict[str, float] | None:
        """For scoring only (evals). Tools never call this.

        Args:
            day: The day whose actual is wanted.

        Returns:
            Observed values by variable, or None when the day is missing or incomplete.
        """
        rec = self.records.get(day)
        return rec.actual if rec else None


def save_live_forecast(rows: dict[str, dict], issued: dt.date, live_dir: Path = LIVE_DIR) -> Path:
    """Keep today's forecast so future runs have a forecast archive of our own.

    Args:
        rows: Forecast values by day (YYYY-MM-DD), then by variable.
        issued: The day the forecast was issued; it names the file.
        live_dir: Folder to save into; created if missing.

    Returns:
        The path written.
    """
    live_dir.mkdir(parents=True, exist_ok=True)
    path = _live_path(live_dir, issued)
    path.write_text(json.dumps(rows, indent=1), encoding="utf-8")
    return path


def default_store() -> Store:
    """The store chosen by AGENT_STORE: "db" for Postgres, anything else for the CSV.

    Returns:
        A DjangoStore (after setting up Django) or a FileStore.
    """
    if os.environ.get("AGENT_STORE", "file").lower() == "db":
        import django

        os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
        django.setup()
        from weather.store import DjangoStore

        return DjangoStore()
    return FileStore()
