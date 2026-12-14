"""One row per model call, from weather-agent or a self-healing agent, for usage and cost."""

import datetime as dt
import logging

from django.db import models, transaction
from django.utils import timezone

from weather.usage_redact import clean

TEXT_KEEP_DAYS = 90  # prompt, payload and response; tokens and cost are kept forever
TEXT_FIELDS = ("prompt", "payload", "response")

log = logging.getLogger(__name__)


class LlmCall(models.Model):
    """One model call: who made it, tokens, cost, and the (redacted) text sent and received."""

    source = models.CharField(max_length=60, help_text='"weather-agent" or "healer:<agent>"')
    run_id = models.CharField(max_length=40, blank=True, default="")
    ticket_id = models.CharField(max_length=40, blank=True, default="")
    created_at = models.DateTimeField(default=timezone.now)
    model = models.CharField(max_length=80)
    input_tokens = models.PositiveIntegerField(default=0)
    output_tokens = models.PositiveIntegerField(default=0)
    est_cost_usd = models.FloatField(null=True, blank=True)
    cost_basis = models.CharField(max_length=40, blank=True, default="")
    latency_ms = models.FloatField(null=True, blank=True)
    stop_reason = models.CharField(max_length=40, blank=True, default="")
    prompt = models.TextField(blank=True, default="", help_text="system plus messages")
    payload = models.TextField(blank=True, default="", help_text="request body: tools, settings")
    response = models.TextField(blank=True, default="")
    truncated = models.BooleanField(default=False, help_text="a text field was cut to the cap")

    class Meta:
        """Newest first; indexed for the period summaries and the source filter."""

        ordering = ["-created_at"]
        indexes = [models.Index(fields=["created_at"]), models.Index(fields=["source"])]

    def save(self, *args: object, **kwargs: object) -> None:
        """Redact and cap the text fields on every save, so no writer can skip it."""
        for name in TEXT_FIELDS:
            text, cut = clean(getattr(self, name))
            setattr(self, name, text)
            self.truncated = self.truncated or cut
        super().save(*args, **kwargs)


def purge_old_text(now: dt.datetime | None = None, using: str = "default") -> int:
    """Blank the text of calls older than TEXT_KEEP_DAYS; return how many rows changed."""
    cutoff = (now or timezone.now()) - dt.timedelta(days=TEXT_KEEP_DAYS)
    old = LlmCall.objects.using(using).filter(created_at__lt=cutoff)
    return old.exclude(prompt="", payload="", response="").update(**dict.fromkeys(TEXT_FIELDS, ""))


def save_calls(calls: list[dict], using: str = "default") -> int:
    """Save call records (agent/usage.py) via LlmCall.save(); a DB failure is logged, gives 0."""
    try:
        # All or nothing; a savepoint inside an outer transaction keeps that one usable.
        with transaction.atomic(using=using):
            for fields in calls:
                LlmCall(**fields).save(using=using)
    except Exception:
        log.exception("could not save %d model calls", len(calls))
        return 0
    return len(calls)
