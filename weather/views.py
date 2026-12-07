"""JSON API and the React page for local use (no auth yet)."""

from __future__ import annotations

import datetime as dt
import json
import logging
import queue
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from types import ModuleType
from typing import Any

from django.conf import settings
from django.db import DatabaseError, connections
from django.db.models import Count, Max
from django.http import HttpRequest, HttpResponse, JsonResponse, StreamingHttpResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from agent import engine_for
from agent.llm import ModelError, make_model
from agent.output import VALUE_KEYS
from agent.sky import legend, shown_answer
from weather.models import AgentRun, DailyActual, ForecastSnapshot
from weather.persist import save_run
from weather.store import DjangoStore

log = logging.getLogger(__name__)

MAX_QUESTION_CHARS = 500
MAX_RUNS_LISTED = 50
FRONTEND_INDEX = Path(settings.BASE_DIR) / "frontend" / "dist" / "index.html"


def is_known_model(kind: str) -> bool:
    """Whether the API accepts this model name.

    Args:
        kind: The `model` field of the request.

    Returns:
        True for "scripted", "subapi" and "subapi/<model>".
    """
    if kind in ("scripted", "subapi"):
        return True
    return kind.startswith("subapi/") and len(kind) > len("subapi/")


@csrf_exempt  # JSON-only (see below); add auth and CSRF before exposing it beyond localhost
@require_POST
def ask(request: HttpRequest) -> HttpResponse:
    """Run the agent on one question and save the run (POST /api/ask).

    The JSON body takes `question` (required, cut to MAX_QUESTION_CHARS), `as_of`
    (YYYY-MM-DD, default today), `engine` ("graph" or "raw") and `model` ("scripted",
    "subapi" or "subapi/<model>"; the subAPI models only when settings.API_ALLOW_CLAUDE
    is on). With `"stream": true` the reply is JSON lines instead: each step as it happens,
    then a `done` line carrying the status and body below (see `_stream_run`).

    Args:
        request: The incoming POST request with a JSON body.

    Returns:
        The saved run id, answer, guardrail notes and totals; or an `error` with status
        400 (bad body), 403 (Claude switched off), 415 (not JSON), 500 (unexpected
        failure), 502 (model failed) or 503 (database unavailable).
    """
    # A cross-site page cannot send application/json without a CORS preflight, which this
    # server never approves, so requiring it blocks drive-by form or text/plain posts.
    if request.content_type != "application/json":
        return JsonResponse({"error": "Content-Type must be application/json"}, status=415)
    try:
        body = json.loads(request.body or b"{}")
        question = str(body["question"]).strip()[:MAX_QUESTION_CHARS]
        as_of = dt.date.fromisoformat(body.get("as_of") or dt.date.today().isoformat())
        engine = engine_for(body.get("engine", "graph"))
        model_kind = str(body.get("model", "scripted"))
        if not is_known_model(model_kind):
            raise ValueError("model must be scripted, subapi or subapi/<model>")
    except (KeyError, ValueError, json.JSONDecodeError) as exc:
        log.warning("POST /api/ask bad request: %s", exc)
        return JsonResponse({"error": f"bad request: {exc}"}, status=400)
    if model_kind != "scripted" and not settings.API_ALLOW_CLAUDE:
        return JsonResponse(
            {"error": f"model {model_kind} is switched off for the API (API_ALLOW_CLAUDE)"},
            status=403,
        )
    if not question:
        return JsonResponse({"error": "question is empty"}, status=400)
    if body.get("stream"):
        response = StreamingHttpResponse(
            _stream_run(question, as_of, engine, model_kind),
            content_type="application/x-ndjson",
        )
        response["Cache-Control"] = "no-cache"
        return response
    status, payload = _run_and_save(question, as_of, engine, model_kind)
    return JsonResponse(payload, status=status)


def _run_and_save(
    question: str,
    as_of: dt.date,
    engine: ModuleType,
    model_kind: str,
    on_event: Callable[[dict], None] | None = None,
) -> tuple[int, dict]:
    """Run the agent and save the run, falling back to the offline script if Claude fails.

    When a Claude run cannot be completed (the model call fails, or it gives no usable
    answer after its repair turn), that run is kept as it is and the same question is
    answered again by the offline script, which takes the same steps with no model. The
    reply then carries `fallback`: the model that failed, why, and the failed run's id.
    Database and unexpected errors are not retried.

    Args:
        question: The user's question.
        as_of: The asking day.
        engine: The loop module from `engine_for`.
        model_kind: A model name accepted by `make_model`.
        on_event: Called with each trace event as it happens; None calls nothing.

    Returns:
        As `_run_once`, plus `fallback` when the offline script answered instead.
    """
    status, payload = _run_once(question, as_of, engine, model_kind, on_event)
    if model_kind == "scripted":
        return status, payload
    if status == 502:
        reason = payload["error"]
    elif status == 200 and payload["answer"].get("status") == "error":
        reason = payload["answer"].get("reason") or "no usable answer"
    else:
        return status, payload
    log.warning(
        "POST /api/ask %s failed (%s); answering with the offline script instead",
        model_kind,
        reason,
    )
    fb_status, fb_payload = _run_once(question, as_of, engine, "scripted", on_event)
    if fb_status != 200:
        log.error("POST /api/ask fallback failed too (%s); returning the first error", fb_status)
        return status, payload
    fb_payload["fallback"] = {
        "from": model_kind,
        "reason": reason,
        "failed_run": payload.get("run"),
    }
    return fb_status, fb_payload


def _run_once(
    question: str,
    as_of: dt.date,
    engine: ModuleType,
    model_kind: str,
    on_event: Callable[[dict], None] | None = None,
) -> tuple[int, dict]:
    """Run the agent once, save the run and return the HTTP status and body for it.

    Args:
        question: The user's question.
        as_of: The asking day.
        engine: The loop module from `engine_for`.
        model_kind: A model name accepted by `make_model`.
        on_event: Called with each trace event as it happens; None calls nothing.

    Returns:
        200 with the saved run id, answer, guardrail notes and totals; or 500, 502 or 503
        with an `error`.
    """
    start = time.perf_counter()
    try:
        result = engine.run(
            question, as_of, make_model(model_kind), store=DjangoStore(), on_event=on_event
        )
        run = save_run(result)
    except ModelError as exc:
        log.error("POST /api/ask model failed: %s", exc)
        return 502, {"error": str(exc)}
    except DatabaseError:
        log.exception("POST /api/ask database error")
        return 503, {"error": "the database is not available"}
    except Exception:
        log.exception("POST /api/ask failed unexpectedly")
        return 500, {"error": "internal error; see the server log"}
    log.info(
        "POST /api/ask saved run %s (%s): model %s, status %s, %.0f ms",
        run.id,
        result.run_id,
        model_kind,
        (result.answer or {}).get("status"),
        (time.perf_counter() - start) * 1000,
    )
    return 200, {
        "run": run.id,
        "answer": shown_answer(result.answer, run.trace),
        "guardrail_notes": result.guardrail_notes,
        "totals": result.totals,
    }


def progress_step(record: dict) -> dict | None:
    """The part of a trace event the page shows while a run is going, or None to skip it.

    Tool results are left out, so a step stays small; the full trace is still saved with
    the run. Two exceptions: a failed call keeps its error text, and the forecast lookup
    keeps the day and its three forecast values, which the page shows while the agent
    works.

    Args:
        record: One event as the tracer recorded it.

    Returns:
        A `{"type": "step", ...}` message, or None for events the page does not show.
    """
    event = record["event"]
    step: dict[str, Any] = {"type": "step", "event": event, "t_ms": record["t_ms"]}
    if event == "model_call":
        step |= {
            "turn": record["turn"],
            "latency_ms": record["latency_ms"],
            "tool_calls": [{"name": c["name"]} for c in record["tool_calls"]],
        }
    elif event == "tool_call":
        step |= {
            "name": record["name"],
            "input": record["input"],
            "latency_ms": record["latency_ms"],
            "is_error": record["is_error"],
        }
        if record["is_error"]:
            step["result"] = {"error": record["result"].get("error", "error")}
        elif record["name"] == "get_forecast":
            step["result"] = _forecast_summary(record["result"])
    elif event == "guardrail":
        step["note"] = record["note"]
    elif event == "repair":
        step["problem"] = record["problem"]
    elif event != "model_error":
        return None
    return step


def _forecast_summary(result: dict) -> dict:
    """The day, lead time and three forecast values from a get_forecast result."""
    forecast = result.get("forecast", {})
    return {
        "date": result.get("date"),
        "lead_days": result.get("lead_days"),
        "forecast": {key: forecast.get(key) for key in VALUE_KEYS},
    }


def _stream_run(
    question: str, as_of: dt.date, engine: ModuleType, model_kind: str
) -> Iterator[str]:
    """Run the agent in a worker thread and yield its progress as JSON lines.

    Yields a `start` line, a `step` line for each step as it happens, then one `done` line
    with the HTTP status and body that the plain (non-streamed) request would return.

    Args:
        question: The user's question.
        as_of: The asking day.
        engine: The loop module from `engine_for`.
        model_kind: A model name accepted by `make_model`.

    Yields:
        One JSON object per line.
    """
    messages: queue.Queue[dict] = queue.Queue()

    def on_event(record: dict) -> None:
        step = progress_step(record)
        if step:
            messages.put(step)

    def work() -> None:
        try:
            status, payload = _run_and_save(question, as_of, engine, model_kind, on_event)
        except Exception:  # _run_and_save already catches run errors; this is a backstop
            log.exception("POST /api/ask stream failed unexpectedly")
            status, payload = 500, {"error": "internal error; see the server log"}
        finally:
            connections.close_all()  # this thread's own database connection
        messages.put({"type": "done", "status": status, "body": payload})

    threading.Thread(target=work, name="ask-stream", daemon=True).start()
    yield json.dumps({"type": "start"}) + "\n"
    while True:
        message = messages.get()
        yield json.dumps(message, default=str) + "\n"
        if message["type"] == "done":
            return


@require_GET
def run_detail(request: HttpRequest, run_id: int) -> JsonResponse:
    """Return one saved agent run, trace included (GET /api/runs/<run_id>).

    Args:
        request: The incoming GET request.
        run_id: The AgentRun primary key.

    Returns:
        Every stored field of the run as JSON, or an `error` with status 503 when the
        database is unavailable.

    Raises:
        Http404: If no run has that id.
    """
    try:
        run = get_object_or_404(AgentRun, pk=run_id)
    except DatabaseError:
        log.exception("GET /api/runs/%s database error", run_id)
        return JsonResponse({"error": "the database is not available"}, status=503)
    return JsonResponse(
        {
            "run": run.id,
            "run_id": run.run_id,
            "created_at": run.created_at.isoformat(),
            "question": run.question,
            "as_of": run.as_of.isoformat(),
            "engine": run.engine,
            "model": run.model,
            "answer": shown_answer(run.answer, run.trace),
            "guardrail_notes": run.guardrail_notes,
            "error": run.error,
            "totals": run.totals,
            "trace": run.trace,
        }
    )


def run_summary(run: AgentRun) -> dict:
    """The short form of a saved run, for the history list.

    Args:
        run: A saved agent run.

    Returns:
        Its id, when and what was asked, the engine and model, and the answer's status and
        date. An answered run adds its first and last day, how many days it covers, and the
        first day's corrected values, confidence and kind of day; any other run adds the
        short reason it was not answered.
    """
    answer = shown_answer(run.answer, run.trace) or {}
    status = "error" if run.error else answer.get("status", "error")
    summary = {
        "run": run.id,
        "created_at": run.created_at.isoformat(),
        "question": run.question,
        "as_of": run.as_of.isoformat(),
        "engine": run.engine,
        "model": run.model,
        "status": status,
        "date": answer.get("date"),
    }
    if status == "ok":
        days = answer.get("days") or [{}]
        first = days[0]
        summary["date"] = first.get("date")
        summary["date_to"] = days[-1].get("date")
        summary["days"] = len(days)
        corrected = first.get("corrected") or {}
        summary["corrected"] = {key: corrected.get(key) for key in VALUE_KEYS}
        summary["confidence"] = first.get("confidence")
        summary["sky"] = (first.get("sky") or {}).get("kind")
        summary["rain_chance"] = (first.get("rain_chance") or {}).get("level")
    else:
        summary["reason"] = run.error or answer.get("reason") or ""
    return summary


@require_GET
def runs(request: HttpRequest) -> JsonResponse:
    """List saved runs, newest first (GET /api/runs?limit=20&before=<run>).

    Args:
        request: The incoming GET request; `limit` is cut to 1..MAX_RUNS_LISTED, and
            `before`, when given, lists only runs older than that run id (the next page).

    Returns:
        `{"runs": [...], "more": bool}` with one `run_summary` per run and whether older runs
        remain, or an `error` with status 400 (bad limit or before) or 503 (database
        unavailable).
    """
    try:
        limit = min(max(int(request.GET.get("limit", 20)), 1), MAX_RUNS_LISTED)
        before = int(request.GET["before"]) if request.GET.get("before") else None
    except ValueError:
        return JsonResponse({"error": "limit and before must be whole numbers"}, status=400)
    try:
        query = AgentRun.objects.order_by("-id")
        if before is not None:
            query = query.filter(id__lt=before)
        page = list(query[: limit + 1])
        listed = [run_summary(run) for run in page[:limit]]
    except DatabaseError:
        log.exception("GET /api/runs database error")
        return JsonResponse({"error": "the database is not available"}, status=503)
    log.info("GET /api/runs before=%s -> %d runs", before, len(listed))
    return JsonResponse({"runs": listed, "more": len(page) > limit})


@require_GET
def sky_legend(request: HttpRequest) -> JsonResponse:
    """What each kind-of-day picture means (GET /api/legend). Needs no database.

    Args:
        request: The incoming GET request.

    Returns:
        `{"legend": [...]}` from `agent.sky.legend`, plus the source of the rain bands.
    """
    return JsonResponse(
        {"legend": legend(), "source": "Rain bands: India Meteorological Department"}
    )


@require_GET
def data_status(request: HttpRequest) -> JsonResponse:
    """How fresh the stored data is (GET /api/status).

    `daily_sync` adds new days; the newest actual is about ACTUAL_LAG_DAYS behind today.

    Args:
        request: The incoming GET request.

    Returns:
        Counts and the newest dates of the stored actuals and forecasts, whether the real
        models are switched on, or an `error` with status 503 (database unavailable).
    """
    try:
        actuals = DailyActual.objects.aggregate(days=Count("id"), latest=Max("date"))
        forecasts = ForecastSnapshot.objects.aggregate(
            rows=Count("id"), latest_issued=Max("issued_on"), latest_target=Max("target_date")
        )
    except DatabaseError:
        log.exception("GET /api/status database error")
        return JsonResponse({"error": "the database is not available"}, status=503)

    def iso(day: dt.date | None) -> str | None:
        return day.isoformat() if day else None

    return JsonResponse(
        {
            "actuals": {"days": actuals["days"], "latest": iso(actuals["latest"])},
            "forecasts": {
                "rows": forecasts["rows"],
                "latest_issued": iso(forecasts["latest_issued"]),
                "latest_target": iso(forecasts["latest_target"]),
            },
            "real_models": settings.API_ALLOW_CLAUDE,
        }
    )


@require_GET
def frontend(request: HttpRequest) -> HttpResponse:
    """Serve the built React page (GET /).

    Args:
        request: The incoming GET request.

    Returns:
        frontend/dist/index.html, or a plain-text note (status 503) saying how to build it.
    """
    if not FRONTEND_INDEX.exists():
        return HttpResponse(
            "The React page is not built yet. Run: cd frontend; npm install; npm run build",
            content_type="text/plain; charset=utf-8",
            status=503,
        )
    return HttpResponse(FRONTEND_INDEX.read_text(encoding="utf-8"))
