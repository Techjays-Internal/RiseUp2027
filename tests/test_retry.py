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


# --- Week 3: a bounded multi-retry policy with a strict deadline (the Week 2 grader's lost point) --


async def test_a_hung_attempt_is_cut_at_its_timeout_and_the_call_ends_at_the_budget():
    import asyncio

    policy = RetryPolicy(
        attempts=3, base_delay=0.01, max_delay=0.01, budget_s=0.3, attempt_timeout_s=0.2, min_attempt_s=0.05
    )
    sends = 0

    async def hang():
        nonlocal sends
        sends += 1
        await asyncio.Event().wait()  # an answer that never comes, whatever the HTTP client's timeouts

    loop = asyncio.get_running_loop()
    start = loop.time()
    with pytest.raises(httpx.TimeoutException):
        await send_with_retries(hang, policy)
    assert loop.time() - start < 0.3 + 0.1  # the budget is a promise, not an estimate
    assert sends == 2  # the second attempt got only what was left of the budget


async def test_fast_failures_get_three_attempts_inside_the_fdc_budget():
    from forkcast.nutrition import FDC_RETRY

    assert (FDC_RETRY.attempts, FDC_RETRY.budget_s, FDC_RETRY.min_attempt_s) == (3, 4.5, 0.5)
    fake = Fake(resp(503), resp(503), resp(200))
    assert (await call(fake, FDC_RETRY)).status_code == 200 and fake.sent == 3


async def test_a_last_attempt_starts_when_at_least_the_minimum_is_left():
    policy = RetryPolicy(
        attempts=3, base_delay=0.25, max_delay=1.0, budget_s=4.5, attempt_timeout_s=2.0, min_attempt_s=0.5
    )
    # 503 at once, then a timeout (2 s), then 2.75 s used: 1.75 s left, enough for a short third try
    fake = Fake(resp(503), httpx.ReadTimeout("slow"), resp(200))
    assert (await call(fake, policy)).status_code == 200 and fake.sent == 3
