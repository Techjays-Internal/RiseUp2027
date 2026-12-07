"""Shared provider retry policy (services/retry.py): backoff, jitter, Retry-After, budget, observability.

HTTP is mocked; sleep and clock are injected, so no test waits.
"""

from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import requests

from services.retry import RetryPolicy, collect_attempts, get_with_retries, parse_retry_after
from tests.conftest import fake_http_response

HTTP = "services.retry.requests.get"


def response(status=200, retry_after=None, json_data=None):
    r = fake_http_response(status_code=status, json_data=json_data or {})
    r.headers = {"Retry-After": retry_after} if retry_after is not None else {}
    return r


class FakeClock:
    """Monotonic clock that advances only when the code sleeps (or when told to)."""

    def __init__(self):
        self.now = 0.0
        self.sleeps: list[float] = []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


def run(side_effect, policy, clock=None, timeout=1.0):
    clock = clock or FakeClock()
    with patch(HTTP, side_effect=side_effect) as get:
        outcome = get_with_retries("https://provider.test/x", params={"apikey": "SECRET"}, timeout=timeout,
                                   policy=policy, provider="Test", sleep=clock.sleep, clock=clock, rand=lambda: 1.0)
    return outcome, get, clock


# ---------- backoff ----------

def test_backoff_is_exponential_and_capped():
    policy = RetryPolicy(base_delay=1, max_delay=5, jitter=False)
    assert [policy.backoff(n) for n in (1, 2, 3, 4)] == [1, 2, 4, 5]


def test_jitter_stays_between_half_and_full_delay():
    policy = RetryPolicy(base_delay=2, max_delay=8, jitter=True)
    assert policy.backoff(2, rand=lambda: 0.0) == 2.0   # 50 % of 4
    assert policy.backoff(2, rand=lambda: 1.0) == 4.0   # 100 % of 4


def test_parse_retry_after_seconds_date_and_garbage():
    now = datetime(2026, 12, 17, 10, 0, 0, tzinfo=timezone.utc)
    later = (now + timedelta(seconds=7)).strftime("%a, %d %b %Y %H:%M:%S GMT")
    assert parse_retry_after("3") == 3.0
    assert parse_retry_after(later, now=now) == 7.0
    assert parse_retry_after("soon") is None
    assert parse_retry_after(None) is None
    assert parse_retry_after(12) is None  # not a header string


# ---------- retry decisions ----------

def test_success_first_try_is_not_retried():
    outcome, get, clock = run([response(200)], RetryPolicy(max_retries=2))
    assert outcome.error_type is None and outcome.response.status_code == 200
    assert get.call_count == 1 and clock.sleeps == []
    assert outcome.attempts[0]["decision"] == "done"


def test_retry_success_after_timeout_with_exponential_delays():
    policy = RetryPolicy(max_retries=3, base_delay=1, max_delay=8, jitter=False)
    outcome, get, clock = run([requests.Timeout(), requests.ConnectionError(), response(200)], policy)
    assert outcome.response.status_code == 200
    assert get.call_count == 3
    assert clock.sleeps == [1, 2]
    assert [a["outcome"] for a in outcome.attempts] == ["timeout", "connection_error", "http_200"]
    assert [a["decision"] for a in outcome.attempts] == ["retry", "retry", "done"]


def test_http_429_honours_retry_after():
    policy = RetryPolicy(max_retries=1, base_delay=1, jitter=False, retry_after_cap=10)
    outcome, get, clock = run([response(429, retry_after="4"), response(200)], policy)
    assert outcome.response.status_code == 200
    assert clock.sleeps == [4.0]
    assert outcome.attempts[0]["retry_after_s"] == 4.0


def test_retry_after_longer_than_cap_gives_up_without_waiting():
    policy = RetryPolicy(max_retries=3, retry_after_cap=10)
    outcome, get, clock = run([response(429, retry_after="120")], policy)
    assert get.call_count == 1 and clock.sleeps == []
    assert outcome.response.status_code == 429
    assert outcome.attempts[0]["decision"] == "give_up_retry_after_too_long"


def test_5xx_retried_until_exhausted():
    policy = RetryPolicy(max_retries=2, base_delay=0, jitter=False)
    outcome, get, _ = run([response(503), response(500), response(502)], policy)
    assert get.call_count == 3
    assert outcome.response.status_code == 502
    assert outcome.attempts[-1]["decision"] == "give_up_retries_exhausted"


def test_permanent_client_errors_are_not_retried():
    for status in (400, 401, 403, 404):
        outcome, get, clock = run([response(status)], RetryPolicy(max_retries=3))
        assert get.call_count == 1 and clock.sleeps == [], status
        assert outcome.attempts[0]["decision"] == "done"


def test_request_building_error_is_not_retried():
    outcome, get, _ = run([requests.exceptions.InvalidURL("bad")], RetryPolicy(max_retries=3))
    assert outcome.error_type == "http_error" and get.call_count == 1


def test_budget_bounds_total_time():
    # Each timeout "takes" 10 s; budget 25 s: after attempt 1 (10 s) + 1 s backoff + 10 s next = 21 s, OK;
    # after attempt 2 (21 s) + 2 s + 10 s = 33 s > 25 s, so stop even though retries remain.
    clock = FakeClock()

    def slow_timeout(*args, **kwargs):
        clock.now += 10
        raise requests.Timeout()

    policy = RetryPolicy(max_retries=5, base_delay=1, jitter=False, budget_seconds=25)
    outcome, get, _ = run(slow_timeout, policy, clock=clock, timeout=10)
    assert get.call_count == 2
    assert outcome.error_type == "timeout"
    assert outcome.attempts[-1]["decision"] == "give_up_budget"
    assert clock.now <= 25 + 10


def test_retries_disabled():
    outcome, get, _ = run([requests.Timeout()], RetryPolicy(max_retries=0))
    assert get.call_count == 1
    assert outcome.attempts[0]["decision"] == "give_up_no_retries"


# ---------- observability ----------

def test_attempts_are_collected_and_contain_no_url_or_params():
    policy = RetryPolicy(max_retries=1, base_delay=0, jitter=False)
    with collect_attempts() as attempts:
        run([requests.Timeout(), response(200)], policy)
    assert [a["attempt"] for a in attempts] == [1, 2]
    assert all("latency_ms" in a and a["provider"] == "Test" for a in attempts)
    assert "SECRET" not in repr(attempts) and "provider.test" not in repr(attempts)


def test_retries_are_logged(caplog):
    policy = RetryPolicy(max_retries=1, base_delay=0, jitter=False)
    with caplog.at_level("INFO", logger="services.retry"):
        run([response(503), response(200)], policy)
    assert "Test attempt 1/2: http_503" in caplog.text and "retry" in caplog.text
    assert "SECRET" not in caplog.text
