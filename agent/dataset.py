"""Build the local dataset file from Open-Meteo.

`python -m agent.dataset` downloads observed weather and past forecasts for Chennai and
writes data/chennai_daily.csv: one row per day with the actual values and the forecast
made 1..5 days earlier. No database is touched; loading into Postgres is a separate step
(`python manage.py load_data`).
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
from pathlib import Path

from agent.sources import open_meteo as om

VARS = ("tmax", "tmin", "precip", "wind", "rh")
SCORED_VARS = ("tmax", "tmin", "precip")  # the variables the agent corrects and is scored on
LEADS = (1, 2, 3, 4, 5)
FIRST_FORECAST_DAY = dt.date(2024, 1, 24)  # Previous Runs API has all 5 leads from here
DEFAULT_PATH = Path(__file__).resolve().parent.parent / "data" / "chennai_daily.csv"


def columns() -> list[str]:
    """Column names of the dataset CSV, in file order.

    Returns:
        "date", then actual_<var> for each variable, then f<lead>_<var> for each lead.
    """
    cols = ["date"] + [f"actual_{v}" for v in VARS]
    for lead in LEADS:
        cols += [f"f{lead}_{v}" for v in VARS]
    return cols


def build_rows(
    start: dt.date, end: dt.date, loc: om.Location = om.CHENNAI
) -> list[dict[str, str | float | None]]:
    """Download actuals and past forecasts and join them into one row per day.

    Args:
        start: First day, inclusive.
        end: Last day, inclusive.
        loc: The place to download data for.

    Returns:
        One dict per day keyed by `columns()`; a missing value is None.
    """
    actuals = om.fetch_actuals(loc, start, end)
    forecasts = om.fetch_past_forecasts(loc, start, end, LEADS)
    rows = []
    day = start
    while day <= end:
        key = day.isoformat()
        row: dict[str, str | float | None] = {"date": key}
        for v in VARS:
            row[f"actual_{v}"] = (actuals.get(key) or {}).get(v)
        for lead in LEADS:
            f = forecasts[lead].get(key) or {}
            for v in VARS:
                row[f"f{lead}_{v}"] = f.get(v)
        rows.append(row)
        day += dt.timedelta(days=1)
    return rows


def write_csv(rows: list[dict[str, str | float | None]], path: Path = DEFAULT_PATH) -> Path:
    """Write the rows to a CSV file, with None written as an empty cell.

    Args:
        rows: Rows as returned by `build_rows`.
        path: Where to write; missing folders are created.

    Returns:
        The path written.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=columns())
        writer.writeheader()
        for row in rows:
            writer.writerow({k: ("" if row.get(k) is None else row[k]) for k in columns()})
    return path


def main(argv: list[str] | None = None) -> None:
    """Build the dataset file from the command line and print a one-line summary.

    Args:
        argv: Command-line arguments without the program name; None reads sys.argv.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", default=FIRST_FORECAST_DAY.isoformat())
    parser.add_argument("--end", default=(dt.date.today() - dt.timedelta(days=1)).isoformat())
    parser.add_argument("--out", default=str(DEFAULT_PATH))
    args = parser.parse_args(argv)
    start, end = dt.date.fromisoformat(args.start), dt.date.fromisoformat(args.end)
    rows = build_rows(start, end)
    path = write_csv(rows, Path(args.out))
    complete = sum(1 for r in rows if r["actual_tmax"] is not None and r["f1_tmax"] is not None)
    print(f"Wrote {len(rows)} days to {path} ({complete} with both actual and 1-day forecast)")


if __name__ == "__main__":
    main()
