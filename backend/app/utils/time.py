"""Time helpers. `utcnow` for storage; `now_local` / `today_local` for anything the
business sees ("today", "tomorrow"), in the configured business timezone."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _tz():
    from app.core.config import settings  # local import: config imports nothing from here

    if settings.timezone:
        try:
            return ZoneInfo(settings.timezone)
        except ZoneInfoNotFoundError:
            pass
    return datetime.now().astimezone().tzinfo  # server local time


def now_local() -> datetime:
    return datetime.now(_tz())


def today_local() -> date:
    return now_local().date()


def tomorrow_local() -> date:
    return today_local() + timedelta(days=1)


def time_context() -> str:
    """The real current date/time, for agent system prompts (models don't know it)."""
    now = now_local()
    tomorrow = now.date() + timedelta(days=1)
    offset = now.strftime("%z")
    offset = f"UTC{offset[:3]}:{offset[3:]}" if offset else "UTC"
    tz_name = getattr(now.tzinfo, "key", None) or now.strftime("%Z") or "local"
    return (
        f"Current date and time: {now:%A, %d %B %Y, %H:%M} ({tz_name}, {offset}). "
        f"Today is {now.date().isoformat()}; tomorrow is {tomorrow:%A} {tomorrow.isoformat()}. "
        "Always use these for 'today', 'tomorrow', 'this week' etc. - never guess the date."
    )
