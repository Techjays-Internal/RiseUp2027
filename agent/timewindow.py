"""Turn a chat message ("how is my last 6 hours looking?", "check between Jul 17 10:00 and Jul 18 02:00")
into a concrete UTC time window.

"Now" is the end of the connected data, not the wall clock: a sample log from 2020 would otherwise answer
every "last 6 hours" with an empty window. The note on the result tells the user exactly what was used.
Common phrasings are parsed deterministically (free, instant, predictable); anything else goes to a small model.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Callable

MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov",
                                      "dec"], 1)}
NUM_WORDS = {w: i for i, w in enumerate(["zero", "one", "two", "three", "four", "five", "six", "seven", "eight",
                                         "nine", "ten", "eleven", "twelve"])} | {"a": 1, "an": 1}
UNIT = {"m": "minutes", "min": "minutes", "mins": "minutes", "minute": "minutes", "minutes": "minutes",
        "h": "hours", "hr": "hours", "hrs": "hours", "hour": "hours", "hours": "hours",
        "d": "days", "day": "days", "days": "days", "week": "weeks", "weeks": "weeks"}
DEFAULT_HOURS = 6

_MON = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
_ISO = re.compile(r"(\d{4})-(\d{2})-(\d{2})")
_MD = re.compile(rf"\b{_MON}\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(\d{{4}}))?\b")
_DM = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+{_MON}(?:,?\s+(\d{{4}}))?\b")
_TIME = re.compile(r"(?<![\d-])(\d{1,2})(?::(\d{2}))(?::\d{2})?\s*(am|pm)?|\b(\d{1,2})\s*(am|pm)\b")
_REL = re.compile(r"\b(?:last|past|previous|prior|latest|recent)\s+(?:(\d+(?:\.\d+)?|" + "|".join(NUM_WORDS) +
                  r")\s*)?(minutes?|mins?|hours?|hrs?|days?|weeks?|h|d)\b")
_REL_BARE = re.compile(r"\b(\d+(?:\.\d+)?)\s*(minutes?|mins?|hours?|hrs?|days?|weeks?|h|d)\b")
_RANGE = [re.compile(r"\bbetween\b(.+?)\band\b(.+)"), re.compile(r"\bfrom\b(.+?)\b(?:to|until|till|through|thru)\b(.+)"),
          re.compile(r"(.+?)\s+(?:to|until|till|through|thru)\s+(.+)")]


@dataclass
class Window:
    start: datetime | None = None
    end: datetime | None = None
    note: str = ""
    clarify: str | None = None  # set when we cannot decide: shown to the user instead of running


def _fmt(d: datetime) -> str:
    return d.strftime("%b %d %H:%M")


def _num(tok: str | None) -> float:
    if tok is None:
        return 1.0
    return float(NUM_WORDS[tok]) if tok in NUM_WORDS else float(tok)


def _delta(n: float, unit: str) -> timedelta:
    return timedelta(**{UNIT[unit]: n})


def _day(d: datetime) -> datetime:
    return d.replace(hour=0, minute=0, second=0, microsecond=0)


def _parse_date(s: str, anchor: datetime) -> tuple[datetime | None, bool]:
    """(midnight of the date mentioned, found?). Words like today/yesterday count as dates."""
    if m := _ISO.search(s):
        return datetime(int(m[1]), int(m[2]), int(m[3]), tzinfo=timezone.utc), True
    if m := _MD.search(s):
        mon, day, yr = MONTHS[m[1][:3]], int(m[2]), int(m[3] or anchor.year)
    elif m := _DM.search(s):
        day, mon, yr = int(m[1]), MONTHS[m[2][:3]], int(m[3] or anchor.year)
    elif "yesterday" in s:
        return _day(anchor) - timedelta(days=1), True
    elif "today" in s or "tonight" in s:
        return _day(anchor), True
    else:
        return None, False
    try:
        return datetime(yr, mon, day, tzinfo=timezone.utc), True
    except ValueError:
        return None, False


def _parse_time(s: str) -> timedelta | None:
    s = _ISO.sub(" ", s)
    for m in _TIME.finditer(s):
        h, mi, ap = (m[1], m[2], m[3]) if m[1] else (m[4], None, m[5])
        h, mi = int(h), int(mi or 0)
        if ap:
            if not 1 <= h <= 12:
                continue
            h = h % 12 + (12 if ap == "pm" else 0)
        if 0 <= h < 24 and 0 <= mi < 60:
            return timedelta(hours=h, minutes=mi)
    if "midnight" in s:
        return timedelta(0)
    if "noon" in s:
        return timedelta(hours=12)
    return None


def _parse_point(s: str, anchor: datetime, default_day: datetime, *, is_end: bool) -> tuple[datetime | None, bool]:
    """A single point in time. Date only -> start of day, or end of day when it is the range end."""
    day, has_day = _parse_date(s, anchor)
    t = _parse_time(s)
    if not has_day and t is None:
        return None, False
    base = day if has_day else default_day
    if t is not None:
        return base + t, True
    return (base + timedelta(days=1) if is_end else base), True


def _rules(msg: str, lo: datetime, hi: datetime) -> Window | None:
    m_ = msg.lower()
    for rx in _RANGE:
        if not (m := rx.search(m_)):
            continue
        a, b = m[1], m[2]
        sd, _ = _parse_date(a, hi)
        start, ok1 = _parse_point(a, hi, _day(hi), is_end=False)
        end, ok2 = _parse_point(b, hi, sd or _day(hi), is_end=True)
        if ok1 and ok2:
            if end <= start and _parse_date(b, hi)[1] is False:  # "10pm to 2am": the end is the next day
                end += timedelta(days=1)
            return Window(start, end, "")
    if m := _REL.search(m_) or _REL_BARE.search(m_):
        n, unit = (_num(m[1]), m[2])
        d = _delta(n, unit)
        return Window(hi - d, hi, f"'{m[0]}' = the last {_pretty(d)} of your data (it ends {_fmt(hi)} UTC)")
    if re.search(r"\b(yesterday|today|tonight)\b", m_) or _parse_date(m_, hi)[1]:
        day, _ = _parse_date(m_, hi)
        t = _parse_time(m_)
        if t is not None:
            return Window(day + t, day + t + timedelta(hours=1), "only a start time was given, so I used one hour from it")
        if "today" in m_ or "tonight" in m_:
            return Window(day, hi, "'today' = the last day of your data, from midnight")
        return Window(day, day + timedelta(days=1), "")
    return None


def _pretty(d: timedelta) -> str:
    h = d.total_seconds() / 3600
    if h >= 48 and h % 24 == 0:
        return f"{int(h // 24)} days"
    if h >= 1 and h == int(h):
        return f"{int(h)} hour{'s' if h != 1 else ''}"
    return f"{int(d.total_seconds() // 60)} minutes"


def resolve_window(message: str, data_start: datetime, data_end: datetime, *,
                   llm: Callable[[str, datetime, datetime], Window | None] | None = None) -> Window:
    """Window for `message` inside [data_start, data_end]. Never raises: returns clarify text instead."""
    w = _rules(message, data_start, data_end)
    if w is None:
        w = (llm or llm_window)(message, data_start, data_end)
    if w is None:  # no time mentioned and no model to ask
        d = timedelta(hours=DEFAULT_HOURS)
        w = Window(data_end - d, data_end, f"no time range given, so I used the last {DEFAULT_HOURS} hours of your data "
                                           f"(it ends {_fmt(data_end)} UTC)")
    if w.clarify:
        return w
    have = f"Your data covers {_fmt(data_start)} to {_fmt(data_end)} UTC ({data_start.year})."
    if w.start >= w.end:
        return Window(clarify=f"That range ends before it starts. {have}")
    if w.end <= data_start or w.start >= data_end:
        return Window(clarify=f"That range has no data. {have} Try 'last 6 hours' or a range inside it.")
    s, e = max(w.start, data_start), min(w.end, data_end)
    note = w.note
    if (s, e) != (w.start, w.end):
        note = (note + "; " if note else "") + f"clamped to the data you have ({_fmt(s)} to {_fmt(e)} UTC)"
    return Window(s, e, note)


# --- model fallback for phrasing the rules do not cover ------------------------------------------------------

def llm_window(message: str, data_start: datetime, data_end: datetime) -> Window | None:
    """Ask a small model. Returns None when no model is available (caller then uses the default window)."""
    from pydantic import BaseModel

    class Spec(BaseModel):
        intent: str          # "investigate" or "help"
        start: datetime | None = None
        end: datetime | None = None
        reply: str | None = None   # for "help": a short answer, or a question if the range is ambiguous

    model = os.environ.get("SHERLOG_MODEL", "anthropic/claude-haiku-5-5").replace("/", ":", 1)
    try:
        from pydantic_ai import Agent
        agent = Agent(model, output_type=Spec, instructions=(
            "You turn a chat message into a UTC time window for a log investigation. 'Now' is the END of the data, "
            f"{data_end.isoformat()}; the data starts {data_start.isoformat()}. If the message asks to look at logs "
            "or traffic, set intent='investigate' with start and end; if it gives no time at all, use the last "
            f"{DEFAULT_HOURS} hours. If it is a greeting or a question about what you can do, set intent='help' and "
            "reply in one or two sentences, mentioning examples like 'how is my last 6 hours looking?'. If the "
            "range is ambiguous, set intent='help' and ask one short question. Never invent times outside the data."),
            retries={"output": 1})
        out = agent.run_sync(message, model_settings={"max_tokens": 300}).output
    except Exception:
        return None
    if out.intent == "help" or out.start is None or out.end is None:
        return Window(clarify=out.reply or "Ask me about a time range, e.g. 'how is my last 6 hours looking?'")
    tz = lambda d: d if d.tzinfo else d.replace(tzinfo=timezone.utc)  # noqa: E731
    return Window(tz(out.start), tz(out.end), "time range interpreted by the model")
