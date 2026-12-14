"""Week 2 harness: retries with backoff, simulated failures, loop guard, token budget. All offline."""
import asyncio
import json

import pytest

from agent.config import Settings
from agent.harness import Retrier, RetryPolicy, is_transient
from agent.tools import Toolbox, always_yes
from agent.trace import Tracer
from raw_loop.loop import run_raw
from tests.test_raw_loop import FakeClient, FakeToolbox, _resp
from tests.test_tools import NOTES, settings  # noqa: F401  (fixture)


class Http(Exception):
    def __init__(self, code):
        super().__init__(f"HTTP {code}")
        self.status_code = code


def _flaky(failures, code=504):
    calls = {"n": 0}

    def fn():
        calls["n"] += 1
        if calls["n"] <= failures:
            raise Http(code)
        return "ok"
    return fn, calls


def _records(tr, kind):
    return [json.loads(line) for line in tr.path.read_text().splitlines() if json.loads(line)["type"] == kind]


def _retrier(tr, **kw):
    slept = []
    return Retrier(tr, RetryPolicy(attempts=3, base_s=2.0, sleep=slept.append, **kw)), slept


def test_transient_errors_are_retried_with_backoff(tmp_path):
    tr = Tracer("t", runs_dir=tmp_path)
    r, slept = _retrier(tr)
    fn, calls = _flaky(2)
    assert r.call(fn) == "ok" and calls["n"] == 3
    assert slept == [2.0, 4.0]  # exponential backoff
    assert [x["attempt"] for x in _records(tr, "retry")] == [1, 2]


def test_non_transient_error_is_not_retried(tmp_path):
    tr = Tracer("t", runs_dir=tmp_path)
    r, slept = _retrier(tr)
    fn, calls = _flaky(1, code=400)
    with pytest.raises(Http):
        r.call(fn)
    assert calls["n"] == 1 and slept == []


def test_gives_up_after_max_attempts(tmp_path):
    tr = Tracer("t", runs_dir=tmp_path)
    r, _ = _retrier(tr)
    fn, calls = _flaky(99)
    with pytest.raises(Http):
        r.call(fn)
    assert calls["n"] == 3 and len(_records(tr, "retry")) == 2


def test_async_calls_are_retried(tmp_path):
    tr = Tracer("t", runs_dir=tmp_path)
    r, slept = _retrier(tr)
    fn, calls = _flaky(1)

    async def afn():
        return fn()
    assert asyncio.run(r.acall(afn)) == "ok" and calls["n"] == 2 and slept == [2.0]


def test_simulated_failures_exercise_the_retry_path(tmp_path):
    tr = Tracer("t", runs_dir=tmp_path)
    r, _ = _retrier(tr, simulate_failures=1)
    fn, calls = _flaky(0)
    assert r.call(fn) == "ok" and calls["n"] == 1  # the injected 504 happens before the real call
    assert "simulated" in _records(tr, "retry")[0]["error"]


def test_transient_classification():
    assert is_transient(Http(504)) and is_transient(Http(429)) and is_transient(Http(503))
    assert not is_transient(Http(400)) and not is_transient(ValueError("x"))

    class APITimeoutError(Exception):
        pass
    assert is_transient(APITimeoutError())


def test_loop_guard_blocks_repeated_identical_calls(settings):  # noqa: F811
    tb = Toolbox(settings, notes_text=NOTES, confirmer=always_yes)
    args = json.dumps({"query": "paywall"})
    first, second = tb.dispatch("find_text", args), tb.dispatch("find_text", args)
    assert not first.startswith("ERROR") and second == first
    third = tb.dispatch("find_text", args)
    assert third.startswith("ERROR: repeated call")
    assert not tb.dispatch("find_text", json.dumps({"query": "other"})).startswith("ERROR")


def test_raw_loop_stops_on_token_budget(tmp_path):
    s = Settings(base_url="x", api_key="x", model="claude", max_steps=10, app_dir=tmp_path, max_tokens=20)
    tr = Tracer("t", runs_dir=tmp_path)
    out = run_raw("sys", "user", FakeToolbox(), tr, s, client=FakeClient([]))  # 12 tokens per step
    assert out.startswith("STOPPED: token budget (20)")
    summary = json.loads(tr.path.read_text().splitlines()[-1])
    assert summary["outcome"] == "budget" and summary["model_calls"] == 2


def test_raw_loop_retries_a_504(tmp_path):
    class Flaky(FakeClient):
        def _create(self, **kw):
            if not self.seen:
                self.seen.append("504")
                raise Http(504)
            return super()._create(**kw)
    s = Settings(base_url="x", api_key="x", model="claude", max_steps=5, app_dir=tmp_path, retry_base_s=0.0)
    tr = Tracer("t", runs_dir=tmp_path)
    out = run_raw("sys", "user", FakeToolbox(), tr, s, client=Flaky([_resp(content="Done")]))
    assert out == "Done"
    assert json.loads(tr.path.read_text().splitlines()[-1])["retries"] == 1
