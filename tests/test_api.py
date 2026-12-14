"""The JSON API refuses cross-site style posts and real model runs unless switched on."""

import json
import os
from types import SimpleNamespace

import django
import pytest

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

from django.test import RequestFactory, override_settings  # noqa: E402

from weather import views  # noqa: E402

BODY = json.dumps({"question": "Will it rain in Chennai tomorrow?", "model": "subapi"})


@pytest.mark.parametrize(
    "content_type",
    ["text/plain", "application/x-www-form-urlencoded", "multipart/form-data; boundary=x"],
)
def test_ask_rejects_non_json_posts(content_type):
    request = RequestFactory().post("/api/ask", data=BODY, content_type=content_type)
    assert views.ask(request).status_code == 415


@override_settings(API_ALLOW_CLAUDE=False)
def test_ask_refuses_claude_when_switched_off():
    request = RequestFactory().post("/api/ask", data=BODY, content_type="application/json")
    response = views.ask(request)
    assert response.status_code == 403
    assert "API_ALLOW_CLAUDE" in json.loads(response.content)["error"]


def test_ask_returns_503_when_database_is_down(monkeypatch):
    from django.db import OperationalError

    def broken(*_args, **_kwargs):
        raise OperationalError("connection refused")

    monkeypatch.setattr(views, "DjangoStore", broken)
    body = json.dumps({"question": "Will it rain in Chennai tomorrow?"})
    request = RequestFactory().post("/api/ask", data=body, content_type="application/json")
    response = views.ask(request)
    assert response.status_code == 503
    assert "connection refused" not in response.content.decode()


# ---------------------------------------------------------------- React page support


class _FakeRuns:
    """Stands in for AgentRun.objects: order_by(...)[:n] returns the stored runs."""

    def __init__(self, rows):
        self.rows = rows

    def order_by(self, *_fields):
        return self

    def filter(self, id__lt):
        return _FakeRuns([r for r in self.rows if r.id < id__lt])

    def __getitem__(self, cut):
        return self.rows[cut]


def _run(run_id, answer, error=""):
    import datetime as dt
    from types import SimpleNamespace

    return SimpleNamespace(
        id=run_id,
        created_at=dt.datetime(2026, 12, 5, 9, 0, tzinfo=dt.UTC),
        question="Will it rain in Chennai tomorrow?",
        as_of=dt.date(2026, 11, 18),
        engine="graph",
        model="scripted",
        answer=answer,
        error=error,
        trace=[],
    )


def test_runs_lists_summaries(monkeypatch):
    from types import SimpleNamespace

    answered = {
        "status": "ok",
        "date": "2026-11-19",
        "confidence": "medium",
        "corrected": {"tmax_c": 31.2, "tmin_c": 24.5, "precip_mm": 3.0},
        "sky": {"kind": "light_rain", "label": "Light rain"},
    }
    rows = [
        _run(2, answered),
        _run(1, {"status": "unsupported", "reason": "x"}),
        _run(0, None, error="model failed"),
    ]
    monkeypatch.setattr(views, "AgentRun", SimpleNamespace(objects=_FakeRuns(rows)))
    response = views.runs(RequestFactory().get("/api/runs"))
    listed = json.loads(response.content)["runs"]
    assert [r["status"] for r in listed] == ["ok", "unsupported", "error"]
    assert listed[0]["date"] == "2026-11-19" and listed[0]["run"] == 2
    assert listed[0]["corrected"] == {"tmax_c": 31.2, "tmin_c": 24.5, "precip_mm": 3.0}
    assert listed[0]["confidence"] == "medium" and listed[0]["sky"] == "light_rain"
    assert listed[0]["rain_chance"] is None
    assert listed[1]["reason"] == "x" and "corrected" not in listed[1]
    assert listed[2]["reason"] == "model failed"


def test_runs_rejects_bad_limit():
    assert views.runs(RequestFactory().get("/api/runs?limit=abc")).status_code == 400
    assert views.runs(RequestFactory().get("/api/runs?before=x")).status_code == 400


def test_runs_pages_with_before(monkeypatch):
    from types import SimpleNamespace

    rows = [_run(i, None, error="e") for i in range(5, 0, -1)]
    monkeypatch.setattr(views, "AgentRun", SimpleNamespace(objects=_FakeRuns(rows)))

    def page(query):
        return json.loads(views.runs(RequestFactory().get(f"/api/runs?{query}")).content)

    first = page("limit=2")
    assert [r["run"] for r in first["runs"]] == [5, 4] and first["more"] is True
    last = page("limit=2&before=2")
    assert [r["run"] for r in last["runs"]] == [1] and last["more"] is False


def test_status_reports_latest_dates(monkeypatch):
    import datetime as dt
    from types import SimpleNamespace

    def manager(result):
        return SimpleNamespace(objects=SimpleNamespace(aggregate=lambda **_: result))

    monkeypatch.setattr(views, "DailyActual", manager({"days": 9, "latest": dt.date(2026, 12, 3)}))
    monkeypatch.setattr(
        views,
        "ForecastSnapshot",
        manager({"rows": 45, "latest_issued": dt.date(2026, 12, 4), "latest_target": None}),
    )
    body = json.loads(views.data_status(RequestFactory().get("/api/status")).content)
    assert body["actuals"] == {"days": 9, "latest": "2026-12-03"}
    assert body["forecasts"]["latest_issued"] == "2026-12-04"
    assert body["forecasts"]["latest_target"] is None


@pytest.mark.parametrize(
    ("kind", "known"),
    [
        ("scripted", True),
        ("claude", False),
        ("subapi", True),
        ("subapi/claude-sonnet-5-5", True),
        ("subapi/", False),
        ("gpt", False),
    ],
)
def test_known_models(kind, known):
    assert views.is_known_model(kind) is known


@override_settings(API_ALLOW_CLAUDE=False)
def test_ask_refuses_subapi_when_switched_off():
    body = json.dumps({"question": "Will it rain in Chennai tomorrow?", "model": "subapi"})
    request = RequestFactory().post("/api/ask", data=body, content_type="application/json")
    assert views.ask(request).status_code == 403


def test_frontend_explains_how_to_build_when_missing(monkeypatch, tmp_path):
    monkeypatch.setattr(views, "FRONTEND_INDEX", tmp_path / "missing.html")
    response = views.frontend(RequestFactory().get("/"))
    assert response.status_code == 503 and b"npm run build" in response.content


def test_legend_needs_no_database():
    response = views.sky_legend(RequestFactory().get("/api/legend"))
    data = json.loads(response.content)
    assert response.status_code == 200
    assert len(data["legend"]) == 8 and data["legend"][0] == {
        "kind": "dry",
        "label": "Dry",
        "rule": "Under 2.5 mm of rain",
    }


def test_ask_streams_each_step_then_the_answer(monkeypatch):
    """A scripted run sends its steps as they happen, then the saved answer."""
    monkeypatch.setattr(views, "DjangoStore", lambda: None)  # the tools read the CSV store
    monkeypatch.setattr(views, "save_run", lambda result: SimpleNamespace(id=42, trace=[]))
    monkeypatch.setattr(views.connections, "close_all", lambda: None)
    body = json.dumps(
        {
            "question": "What will the weather be in Chennai on 2026-11-20?",
            "as_of": "2026-11-18",
            "model": "scripted",
            "stream": True,
        }
    )
    request = RequestFactory().post("/api/ask", data=body, content_type="application/json")
    response = views.ask(request)
    assert response["Content-Type"] == "application/x-ndjson"
    lines = [json.loads(x) for x in b"".join(response.streaming_content).splitlines()]
    assert lines[0] == {"type": "start"}
    steps = [x for x in lines if x["type"] == "step"]
    assert [s["event"] for s in steps][:2] == ["model_call", "tool_call"]
    assert steps[1]["name"] == "get_forecast"
    assert steps[1]["result"]["date"] == "2026-11-20" and steps[1]["result"]["lead_days"] == 2
    assert set(steps[1]["result"]["forecast"]) == {"tmax_c", "tmin_c", "precip_mm"}
    done = lines[-1]
    assert done["type"] == "done" and done["status"] == 200
    assert done["body"]["run"] == 42 and done["body"]["answer"]["status"] == "ok"


def test_ask_stream_reports_a_failed_run_in_the_done_line(monkeypatch):
    from django.db import OperationalError

    def broken(*_args, **_kwargs):
        raise OperationalError("connection refused")

    monkeypatch.setattr(views, "DjangoStore", broken)
    monkeypatch.setattr(views.connections, "close_all", lambda: None)
    body = json.dumps({"question": "Rain tomorrow?", "stream": True})
    request = RequestFactory().post("/api/ask", data=body, content_type="application/json")
    lines = [json.loads(x) for x in b"".join(views.ask(request).streaming_content).splitlines()]
    assert lines[-1] == {
        "type": "done",
        "status": 503,
        "body": {"error": "the database is not available"},
    }


def test_progress_step_keeps_tool_results_out():
    record = {
        "event": "tool_call",
        "t_ms": 5.0,
        "name": "get_past_errors",
        "input": {"lead_days": 2},
        "latency_ms": 1.0,
        "is_error": False,
        "result": {"rows": list(range(500))},
    }
    assert "result" not in views.progress_step(record)
    assert views.progress_step({"event": "run_end", "t_ms": 1.0}) is None


def test_progress_step_keeps_only_the_forecast_values():
    record = {
        "event": "tool_call",
        "t_ms": 5.0,
        "name": "get_forecast",
        "input": {"location": "Chennai", "date": "2026-11-20"},
        "latency_ms": 0.3,
        "is_error": False,
        "result": {
            "location": "Chennai",
            "date": "2026-11-20",
            "issued_on": "2026-11-18",
            "lead_days": 2,
            "forecast": {"tmax_c": 30.1, "tmin_c": 24.0, "precip_mm": 3.2, "wind_max_kmh": 18},
            "source": "Open-Meteo (CC BY 4.0)",
        },
    }
    assert views.progress_step(record)["result"] == {
        "date": "2026-11-20",
        "lead_days": 2,
        "forecast": {"tmax_c": 30.1, "tmin_c": 24.0, "precip_mm": 3.2},
    }


def _fake_runs(monkeypatch, outcomes):
    """Make _run_once return the given (status, payload) per model, recording each call."""
    calls = []

    def run_once(question, as_of, engine, model_kind, on_event=None):
        calls.append(model_kind)
        return outcomes[model_kind]

    monkeypatch.setattr(views, "_run_once", run_once)
    return calls


SCRIPTED_OK = (200, {"run": 9, "answer": {"status": "ok"}, "guardrail_notes": [], "totals": {}})


@pytest.mark.parametrize(
    "failed, reason",
    [
        ((502, {"error": "subAPI error 429"}), "subAPI error 429"),
        (
            (200, {"run": 8, "answer": {"status": "error", "reason": "no usable answer"}}),
            "no usable answer",
        ),
    ],
)
def test_claude_failure_falls_back_to_the_offline_script(monkeypatch, failed, reason):
    calls = _fake_runs(monkeypatch, {"subapi": failed, "scripted": SCRIPTED_OK})
    status, payload = views._run_and_save("q", None, None, "subapi")
    assert calls == ["subapi", "scripted"] and status == 200
    assert payload["run"] == 9 and payload["fallback"]["from"] == "subapi"
    assert payload["fallback"]["reason"] == reason
    assert payload["fallback"]["failed_run"] == failed[1].get("run")


def test_no_fallback_for_scripted_answers_or_database_errors(monkeypatch):
    calls = _fake_runs(monkeypatch, {"subapi": (503, {"error": "db"}), "scripted": SCRIPTED_OK})
    assert views._run_and_save("q", None, None, "subapi") == (503, {"error": "db"})
    assert views._run_and_save("q", None, None, "scripted") == SCRIPTED_OK
    assert calls == ["subapi", "scripted"]


def test_failed_fallback_returns_the_first_error(monkeypatch):
    first = (502, {"error": "subAPI down"})
    _fake_runs(monkeypatch, {"subapi": first, "scripted": (503, {"error": "db"})})
    assert views._run_and_save("q", None, None, "subapi") == first
