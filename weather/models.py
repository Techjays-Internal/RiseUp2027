"""What the agent remembers: actuals, forecasts by lead time, day vectors, and every run."""

from django.db import models
from pgvector.django import VectorField

from agent.analysis import FEATURES
from agent.dataset import VARS


class Location(models.Model):
    """A place the agent has weather for, by name and coordinates (today only Chennai)."""

    name = models.CharField(max_length=80, unique=True)
    latitude = models.FloatField()
    longitude = models.FloatField()

    def __str__(self) -> str:
        return self.name


class WeatherValues(models.Model):
    """The five daily weather numbers shared by actuals and forecasts (abstract, no table)."""

    tmax = models.FloatField(help_text="max temperature, C")
    tmin = models.FloatField(help_text="min temperature, C")
    precip = models.FloatField(help_text="rain, mm")
    wind = models.FloatField(help_text="max wind, km/h")
    rh = models.FloatField(help_text="mean relative humidity, %")

    class Meta:
        """Abstract base: the fields are copied into each subclass's own table."""

        abstract = True

    def values(self) -> dict[str, float]:
        """Return the five weather numbers as a dict keyed by variable name.

        Returns:
            The values of tmax, tmin, precip, wind and rh, in the shape the agent's
            stores and analysis functions expect.
        """
        return {v: getattr(self, v) for v in VARS}


class DailyActual(WeatherValues):
    """Observed weather for a day (Open-Meteo archive, ERA5 blend).

    One row is one location's observed weather on one date.
    """

    location = models.ForeignKey(Location, on_delete=models.CASCADE)
    date = models.DateField()
    source = models.CharField(max_length=40, default="open-meteo-archive")
    fetched_at = models.DateTimeField(auto_now=True)

    class Meta:
        """One actual per location and date, listed by date."""

        unique_together = ("location", "date")
        ordering = ["date"]


class ForecastSnapshot(WeatherValues):
    """What the forecast said about `target_date`, issued `lead_days` earlier.

    One row is one location's forecast for one target date at one lead time.
    """

    location = models.ForeignKey(Location, on_delete=models.CASCADE)
    target_date = models.DateField()
    lead_days = models.PositiveSmallIntegerField()
    issued_on = models.DateField()
    source = models.CharField(max_length=40, default="open-meteo-previous-runs")
    fetched_at = models.DateTimeField(auto_now=True)

    class Meta:
        """One forecast per location, target date and lead; indexed for lead-time lookups."""

        unique_together = ("location", "target_date", "lead_days")
        indexes = [models.Index(fields=["lead_days", "target_date"])]


class FeatureScale(models.Model):
    """Mean and spread used to standardise day vectors for one lead time.

    One row per lead time, rebuilt by `weather.persist.rebuild_vectors`.
    """

    lead_days = models.PositiveSmallIntegerField(unique=True)
    mean = models.JSONField()
    std = models.JSONField()
    n_days = models.PositiveIntegerField()
    computed_at = models.DateTimeField(auto_now=True)


class DayVector(models.Model):
    """Standardised forecast features of one snapshot, searched with pgvector.

    One row per forecast snapshot; `embedding` has one number per entry in FEATURES.
    """

    snapshot = models.OneToOneField(
        ForecastSnapshot, on_delete=models.CASCADE, related_name="vector"
    )
    embedding = VectorField(dimensions=len(FEATURES))


class AgentRun(models.Model):
    """One question put to the agent: what was asked, the answer, and the full trace."""

    run_id = models.CharField(max_length=40, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    question = models.TextField()
    as_of = models.DateField()
    engine = models.CharField(max_length=10)
    model = models.CharField(max_length=60)
    answer = models.JSONField()
    guardrail_notes = models.JSONField(default=list)
    error = models.TextField(blank=True, default="")
    totals = models.JSONField(default=dict)
    trace = models.JSONField(default=list)

    class Meta:
        """Newest runs first."""

        ordering = ["-created_at"]


from weather.usage_models import LlmCall  # noqa: E402, F401  (own file; listed here for Django)
