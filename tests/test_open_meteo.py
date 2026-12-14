"""Open-Meteo requests: timeouts, retries and payload checks.

requests.get, the sleep and the clock are stubbed: no network and no
waiting.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
import requests

from agent.sources import open_meteo as om

URL = om.FORECAST_URL
OK = {"daily": {"time": ["2026-12-11"], **{v: [1.0] for v in om.DAILY_VARS.values()}}}


def reply(status=200, body=OK, headers=None):
    """A requests.Response with this status, JSON body and headers."""
    resp = requests.Response()
    resp.status_code = status
    resp._content = body if isinstance(body, bytes) else json.dumps(body).encode()
    resp.headers.update(headers or {})
    resp.reason = "Reason"
    return resp


class Clock:
    """Fake time: sleeps and timed-out calls move it forward."""

    def __init__(self):
        self.now = 0.0
        self.sleeps = []

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


@pytest.fixture
def clock(monkeypatch):
    fake = Clock()
    monkeypatch.setattr(om, "time", fake)
    return fake


@pytest.fixture
def server(monkeypatch, clock):
    """Stub requests.get: plays queued replies, then times out."""
    stub = SimpleNamespace(replies=[], timeouts=[])

    def get(url, params, timeout, headers):
        stub.timeouts.append(timeout)
        out = stub.replies.pop(0) if stub.replies else requests.ReadTimeout()
        if isinstance(out, requests.ConnectTimeout):
            clock.now += timeout[0]
        elif isinstance(out, requests.Timeout):
            clock.now += sum(timeout)  # worst case: all of it
        if isinstance(out, Exception):
            raise out
        return out

    monkeypatch.setattr(om.requests, "get", get)
    return stub


def test_two_timeouts_then_ok_gives_three_calls_and_two_sleeps(server, clock):
    server.replies += [requests.ConnectTimeout(), requests.ReadTimeout(), reply()]
    assert om._get(URL, {}) == OK
    assert len(server.timeouts) == 3
    assert server.timeouts[0] == (5, 20)
    assert len(clock.sleeps) == 2
    assert 0.75 <= clock.sleeps[0] <= 1.25
    assert 1.5 <= clock.sleeps[1] <= 2.5


def test_no_sleep_after_the_last_try(server, clock):
    server.replies += [requests.ConnectionError()] * 3
    with pytest.raises(RuntimeError, match="after 3 tries"):
        om._get(URL, {})
    assert len(server.timeouts) == 3
    assert len(clock.sleeps) == 2


@pytest.mark.parametrize("tries", [3, 10])
def test_worst_case_stays_within_45_s(server, clock, tries):
    with pytest.raises(RuntimeError):
        om._get(URL, {}, tries=tries)
    # 25 s, a wait of about 1 s, then a try cut short to fit; no third.
    assert len(server.timeouts) == 2
    assert server.timeouts[1][1] < 20
    assert len(clock.sleeps) == 1
    assert clock.now <= 45
