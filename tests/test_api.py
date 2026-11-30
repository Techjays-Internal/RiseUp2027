"""The JSON API refuses cross-site style posts and billed model runs unless switched on."""

import json
import os

import django
import pytest

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

from django.test import RequestFactory, override_settings  # noqa: E402

from weather import views  # noqa: E402

BODY = json.dumps({"question": "Will it rain in Chennai tomorrow?", "model": "claude"})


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
