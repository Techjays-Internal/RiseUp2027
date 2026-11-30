"""Minimal JSON API for the later React front end. Local use only (no auth yet)."""

from __future__ import annotations

import datetime as dt
import json
import logging

from django.conf import settings
from django.db import DatabaseError
from django.http import HttpRequest, JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from agent import engine_for
from agent.llm import ModelError, make_model
from weather.models import AgentRun
from weather.persist import save_run
from weather.store import DjangoStore

log = logging.getLogger(__name__)

MAX_QUESTION_CHARS = 500


@csrf_exempt  # JSON-only (see below); add auth and CSRF before exposing it beyond localhost
@require_POST
def ask(request: HttpRequest) -> JsonResponse:
    """Run the agent on one question and save the run (POST /api/ask).

    The JSON body takes `question` (required, cut to MAX_QUESTION_CHARS), `as_of`
    (YYYY-MM-DD, default today), `engine` ("graph" or "raw") and `model` ("scripted" or
    "claude"; "claude" only when settings.API_ALLOW_CLAUDE is on).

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
        model_kind = body.get("model", "scripted")
        if model_kind not in ("scripted", "claude"):
            raise ValueError("model must be scripted or claude")
    except (KeyError, ValueError, json.JSONDecodeError) as exc:
        log.warning("POST /api/ask bad request: %s", exc)
        return JsonResponse({"error": f"bad request: {exc}"}, status=400)
    if model_kind == "claude" and not settings.API_ALLOW_CLAUDE:
        return JsonResponse(
            {"error": "model claude is switched off for the API (API_ALLOW_CLAUDE)"}, status=403
        )
    if not question:
        return JsonResponse({"error": "question is empty"}, status=400)
    try:
        result = engine.run(question, as_of, make_model(model_kind), store=DjangoStore())
        run = save_run(result)
    except ModelError as exc:
        log.error("POST /api/ask model failed: %s", exc)
        return JsonResponse({"error": str(exc)}, status=502)
    except DatabaseError:
        log.exception("POST /api/ask database error")
        return JsonResponse({"error": "the database is not available"}, status=503)
    except Exception:
        log.exception("POST /api/ask failed unexpectedly")
        return JsonResponse({"error": "internal error; see the server log"}, status=500)
    log.info("POST /api/ask saved run %s (%s)", run.id, result.run_id)
    return JsonResponse(
        {
            "run": run.id,
            "answer": result.answer,
            "guardrail_notes": result.guardrail_notes,
            "totals": result.totals,
        }
    )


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
            "answer": run.answer,
            "guardrail_notes": run.guardrail_notes,
            "error": run.error,
            "totals": run.totals,
            "trace": run.trace,
        }
    )
