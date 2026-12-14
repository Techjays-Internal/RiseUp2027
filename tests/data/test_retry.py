import httpx
import openai
import pytest

from standup_copilot.data.agents.retry import with_backoff
from tests.fakes import RecordingTracer


def status(code):
    return openai.APIStatusError("boom", body=None, response=httpx.Response(
        code, request=httpx.Request("POST", "http://g")))


class Flaky:
    def __init__(self, *outcomes):
        self.outcomes, self.calls = list(outcomes), 0

    def __call__(self):
        self.calls += 1
        out = self.outcomes.pop(0)
        if isinstance(out, Exception):
            raise out
        return out


def run(call, delays=(2.0, 6.0)):
    slept, tracer = [], RecordingTracer()
    try:
        return with_backoff(call, tracer, {"n": 1}, delays=delays, sleep=slept.append,
                            jitter=lambda: 0.0), slept, tracer
    except Exception as e:
        return e, slept, tracer


def test_outages_are_retried_with_growing_waits_and_traced():
    call = Flaky(status(504), openai.APIConnectionError(request=httpx.Request("POST", "u")),
                 "ok")
    result, slept, tracer = run(call)
    assert result == "ok" and slept == [2.0, 6.0] and call.calls == 3
    errors = [e["error"] for e in tracer.entries]
    assert errors[0].startswith("retry 1/2 in 2.0s after APIStatusError")
    assert errors[1].startswith("retry 2/2 in 6.0s after APIConnectionError")


def test_gives_up_after_the_last_retry():
    result, slept, _ = run(Flaky(status(429), status(503), status(502)))
    assert isinstance(result, openai.APIStatusError) and result.status_code == 502
    assert slept == [2.0, 6.0]


@pytest.mark.parametrize("error", [status(400), status(401), ValueError("bad reply")])
def test_genuine_errors_are_not_retried(error):
    call = Flaky(error, "never")
    result, slept, tracer = run(call)
    assert result is error and slept == [] and call.calls == 1 and tracer.entries == []


def test_jitter_adds_at_most_a_quarter():
    slept = []
    with_backoff(Flaky(status(500), "ok"), RecordingTracer(), delays=(4.0,),
                 sleep=slept.append, jitter=lambda: 1.0)
    assert slept == [5.0]
