"""Load data/chennai_daily.csv into Postgres and build the day vectors.

python manage.py load_data            # after `python -m agent.dataset`
"""

from typing import Any

from django.core.management.base import BaseCommand

from agent.dataset import LEADS, VARS
from agent.store import FileStore
from weather.persist import rebuild_vectors, upsert_actuals, upsert_forecasts
from weather.store import chennai


class Command(BaseCommand):
    """Copy every actual and forecast from the Chennai CSV into the database."""

    help = "Load the Chennai CSV into the database and rebuild the pgvector day vectors"

    def handle(self, *args: Any, **opts: Any) -> None:
        """Upsert the CSV's actuals and forecasts, rebuild the vectors and print counts.

        Args:
            *args: Unused positional arguments from Django.
            **opts: Django's options, unused.
        """
        fs = FileStore()
        loc = chennai()
        actuals = {d.isoformat(): r.actual for d, r in fs.records.items() if r.actual}
        by_lead = {
            lead: {
                d.isoformat(): r.forecasts[lead]
                for d, r in fs.records.items()
                if lead in r.forecasts
            }
            for lead in LEADS
        }
        n_act = upsert_actuals(loc, actuals)
        n_fc = upsert_forecasts(loc, by_lead)
        vectors = rebuild_vectors(loc)
        self.stdout.write(
            f"actuals {n_act}, forecasts {n_fc}, "
            f"vectors per lead {vectors} ({len(VARS)} variables)"
        )
