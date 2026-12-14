"""Model-usage API: totals per period, the call list, and one call with its text."""

import calendar
import datetime as dt
import functools
import logging
from collections.abc import Callable

from django.db import DatabaseError
from django.db.models import Avg, Case, Count, QuerySet, Sum, Value, When
from django.db.models.functions import TruncDay, TruncMonth, TruncQuarter, TruncYear
from django.http import HttpRequest, JsonResponse
from django.utils import timezone

from weather.usage_models import TEXT_FIELDS, LlmCall

log = logging.getLogger(__name__)

DB = "default"  # database alias; the tests point it at an in-memory SQLite one
PAGE_SIZE = 50
# Fortnight = month half (1st-15th, 16th-end): cut to the month, split on the day. Local time.
TRUNC = {"day": TruncDay, "fortnight": TruncMonth, "month": TruncMonth}
TRUNC |= {"quarter": TruncQuarter, "year": TruncYear}
LIST_FIELDS = tuple(f.name for f in LlmCall._meta.fields if f.name not in TEXT_FIELDS)


def _db_guard(view: Callable[..., JsonResponse]) -> Callable[..., JsonResponse]:
    """Answer 503, not a stack trace, when the database is down (views are read-only)."""

    @functools.wraps(view)
    def wrapped(request: HttpRequest, *args: object) -> JsonResponse:
        try:
            return view(request, *args)
        except DatabaseError:
            log.exception("%s %s database error", request.method, request.path)
            return JsonResponse({"error": "the database is not available"}, status=503)

    return wrapped


def _calls(request: HttpRequest) -> QuerySet:
    """All calls, or only those of the `source` query parameter when it is given."""
    query, source = LlmCall.objects.using(DB), request.GET.get("source")
    return query.filter(source=source) if source else query


def _period(period: str, start: dt.date, half: int) -> tuple[dt.date, str]:
    """First day and label of one period, such as 2026-01-16 and "2026-01-16..31"."""
    if period == "fortnight":
        first, last = (16, calendar.monthrange(start.year, start.month)[1]) if half else (1, 15)
        return start.replace(day=first), f"{start:%Y-%m}-{first:02d}..{last}"
    labels = {"day": f"{start}", "month": f"{start:%Y-%m}", "year": f"{start.year}"}
    return start, labels.get(period, f"{start.year}-Q{(start.month + 2) // 3}")


@_db_guard
def summary(request: HttpRequest) -> JsonResponse:
    """Totals per `period` (default month) and `source`, newest first: GET /api/usage/summary."""
    period = request.GET.get("period", "month")
    if period not in TRUNC:
        return JsonResponse({"error": f"period must be one of {', '.join(TRUNC)}"}, status=400)
    late = When(created_at__day__gte=16, then=Value(1))
    half = Case(late, default=Value(0)) if period == "fortnight" else Value(0)
    grouped = (
        _calls(request)
        .annotate(start=TRUNC[period]("created_at"), half=half)
        .values("start", "half")
        .annotate(calls=Count("id"), input_tokens=Sum("input_tokens"))
        .annotate(output_tokens=Sum("output_tokens"), cost=Sum("est_cost_usd"))
        .annotate(ms=Avg("latency_ms"))
        .order_by("-start", "-half")
    )
    rows = []
    for row in grouped:
        start, label = _period(period, timezone.localtime(row["start"]).date(), row["half"])
        rows.append({"period_start": start.isoformat(), "period_label": label})
        rows[-1] |= {key: row[key] for key in ("calls", "input_tokens", "output_tokens")}
        cost, ms = round(row["cost"] or 0.0, 6), row["ms"] and round(row["ms"], 1)
        rows[-1] |= {"est_cost_usd": cost, "mean_latency_ms": ms}
    return JsonResponse({"period": period, "rows": rows})


def _fields(call: LlmCall, names: tuple[str, ...]) -> dict:
    """The named fields of one call, plus its time, as JSON-ready values."""
    return {n: getattr(call, n) for n in names} | {"created_at": call.created_at.isoformat()}


@_db_guard
def calls(request: HttpRequest) -> JsonResponse:
    """A page of calls, newest first, no text: GET /api/usage/calls?from=&to=&source=&page=."""
    query, got = _calls(request), request.GET
    try:
        page = int(got.get("page", 1))
        if got.get("from"):
            query = query.filter(created_at__date__gte=dt.date.fromisoformat(got["from"]))
        if got.get("to"):
            query = query.filter(created_at__date__lte=dt.date.fromisoformat(got["to"]))
    except ValueError:
        page = 0
    if page < 1:
        return JsonResponse({"error": "page must be >= 1; from and to YYYY-MM-DD"}, status=400)
    found = [*query.order_by("-created_at", "-id")[(page - 1) * PAGE_SIZE : page * PAGE_SIZE + 1]]
    listed = [_fields(call, LIST_FIELDS) for call in found[:PAGE_SIZE]]
    return JsonResponse({"calls": listed, "page": page, "more": len(found) > PAGE_SIZE})


@_db_guard
def call_detail(request: HttpRequest, call_id: int) -> JsonResponse:
    """One call with its full prompt, payload and response (GET /api/usage/calls/<id>)."""
    try:
        call = LlmCall.objects.using(DB).get(pk=call_id)
    except LlmCall.DoesNotExist:
        return JsonResponse({"error": "no such call"}, status=404)
    return JsonResponse(_fields(call, (*LIST_FIELDS, *TEXT_FIELDS)))
