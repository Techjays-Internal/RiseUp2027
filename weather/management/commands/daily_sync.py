"""Daily job: fetch the newest actuals and past forecasts, save today's forecast.

  python manage.py daily_sync              # last 14 days into the DB + today's forecast
  python manage.py daily_sync --days 30 --refresh-csv

Schedule it once a day (Windows Task Scheduler or cron), after 06:00 IST.
"""

import datetime as dt
import logging
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from agent import dataset
from agent.sources import open_meteo as om
from agent.store import LIVE_DIR, save_live_forecast
from weather.persist import rebuild_vectors, upsert_actuals, upsert_forecasts
from weather.store import chennai

log = logging.getLogger(__name__)


class Command(BaseCommand):
    """Pull recent actuals, past forecasts and today's forecast into the database.

    Also keeps today's live forecast as a JSON file in data/live/ and rebuilds the day
    vectors; with --refresh-csv it rebuilds data/chennai_daily.csv as well.
    """

    help = "Fetch recent actuals and forecasts from Open-Meteo into the database"

    def add_arguments(self, parser: CommandParser) -> None:
        """Add the --days and --refresh-csv options.

        Args:
            parser: The command's argument parser.
        """
        parser.add_argument("--days", type=int, default=14)
        parser.add_argument(
            "--refresh-csv",
            action="store_true",
            help="also rebuild data/chennai_daily.csv (about 3 minutes)",
        )

    def handle(self, *args: Any, days: int, refresh_csv: bool, **opts: Any) -> None:
        """Fetch the last `days` days up to yesterday, save today's forecast, print counts.

        Args:
            *args: Unused positional arguments from Django.
            days: How many past days to fetch, ending yesterday.
            refresh_csv: Also rebuild data/chennai_daily.csv afterwards.
            **opts: Django's other options, unused.
        """
        today = dt.date.today()
        start, end = today - dt.timedelta(days=days), today - dt.timedelta(days=1)
        loc = chennai()
        # Each step saves as it goes, so a failed fetch keeps the steps before it.
        try:
            n_act = upsert_actuals(loc, om.fetch_actuals(om.CHENNAI, start, end))
            n_fc = upsert_forecasts(
                loc, om.fetch_past_forecasts(om.CHENNAI, start, end, dataset.LEADS)
            )
            live = om.fetch_live_forecast(om.CHENNAI)
            path = save_live_forecast(live, today, LIVE_DIR)
            upcoming = {}
            for lead in dataset.LEADS:
                key = (today + dt.timedelta(days=lead)).isoformat()
                if key in live:
                    upcoming.setdefault(lead, {})[key] = live[key]
            n_live = upsert_forecasts(loc, upcoming, source="open-meteo-forecast")
            rebuild_vectors(loc)
        except RuntimeError as exc:  # Open-Meteo failed after its retries
            log.error("daily_sync stopped: %s", exc)
            raise CommandError(f"daily_sync stopped: {exc}") from exc
        self.stdout.write(
            f"{start}..{end}: actuals {n_act}, past forecasts {n_fc}; "
            f"today's forecast {n_live} rows, saved {path}"
        )
        if refresh_csv:
            dataset.main([])
