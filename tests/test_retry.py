import httpx
import pytest

from forkcast.retry import RetryPolicy, send_with_retries

POLICY = RetryPolicy(attempts=3, base_delay=0.25, max_delay=1.0, budget_s=10.0, attempt_timeout_s=2.0)


class Fake:
    """A scripted endpoint plus a fake clock and sleep, so backoff is tested without waiting."""

    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.sent = 0
        self.t = 0.0
        self.slept: list[float] = []

    async def send(self):
        self.sent += 1
        out = self.outcomes.pop(0)
        if isinstance(out, Exception):
            self.t += 2.0  # a timeout costs the whole attempt
            raise out
        return out

    async def sleep(self, s):
        self.slept.append(s)
        self.t += s

    def now(self):
        return self.t


def resp(status, headers=None):
    return httpx.Response(status, headers=headers or {})


async def call(fake, policy=POLICY):
    return await send_with_retries(fake.send, policy, sleep=fake.sleep, now=fake.now, jitter=lambda: 1.0)


async def test_a_success_needs_no_retry():
    fake = Fake(resp(200))
    assert (await call(fake)).status_code == 200
    assert fake.sent == 1 and fake.slept == []


async def test_a_retryable_status_is_retried_with_exponential_backoff():
    fake = Fake(resp(503), resp(503), resp(200))
    assert (await call(fake)).status_code == 200
    assert fake.sent == 3 and fake.slept == [0.25, 0.5]


async def test_a_non_retryable_status_is_returned_at_once():
    fake = Fake(resp(400))
    assert (await call(fake)).status_code == 400
    assert fake.sent == 1


async def test_after_the_last_attempt_the_last_response_is_returned():
    fake = Fake(resp(500), resp(502), resp(504))
    assert (await call(fake)).status_code == 504
    assert fake.sent == 3


async def test_timeouts_are_retried_and_the_last_error_raised():
    fake = Fake(httpx.ReadTimeout("slow"), resp(200))
    assert (await call(fake)).status_code == 200
    fake = Fake(httpx.ReadTimeout("slow"), httpx.ReadTimeout("slow"), httpx.ReadTimeout("slow"))
    with pytest.raises(httpx.ReadTimeout):
        await call(fake)
    assert fake.sent == 3


async def test_retry_after_is_honoured_when_it_fits_the_budget():
    fake = Fake(resp(429, {"Retry-After": "3"}), resp(200))
    assert (await call(fake)).status_code == 200
    assert fake.slept == [3.0]


async def test_no_attempt_starts_that_could_overrun_the_budget():
    tight = RetryPolicy(attempts=3, base_delay=0.25, max_delay=1.0, budget_s=4.5, attempt_timeout_s=2.0)
    # first attempt times out at t=2.0; a second would end by 2.0 + 0.25 + 2.0 = 4.25 <= 4.5
    fake = Fake(httpx.ReadTimeout("slow"), httpx.ReadTimeout("slow"), resp(200))
    with pytest.raises(httpx.ReadTimeout):
        await call(fake, tight)
    assert fake.sent == 2  # a third could end at 4.25 + 0.5 + 2.0 > 4.5


async def test_retry_after_longer_than_the_budget_stops_retrying():
    fake = Fake(resp(429, {"Retry-After": "60"}), resp(200))
    assert (await call(fake)).status_code == 429
    assert fake.sent == 1
