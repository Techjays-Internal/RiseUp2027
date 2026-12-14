"""Week 3: explicit gateway backoff (src/retry.py) against mocked 502 / 429 responses. No gateway."""

import asyncio
import random
import sys
import unittest
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import retry  # noqa: E402


def transport(statuses, headers=None):
    """Inner transport that answers with the given status codes in order; records sleeps."""
    seq = iter(statuses)

    def handler(request):
        code = next(seq)
        if code == "conn":
            raise httpx.ConnectError("refused", request=request)
        return httpx.Response(code, headers=headers or {}, json={"ok": code == 200})

    slept = []

    async def sleep(s):
        slept.append(s)

    t = retry.RetryTransport(httpx.MockTransport(handler), sleep=sleep, rng=random.Random(0))
    return t, slept


def get(t):
    async def go():
        async with httpx.AsyncClient(transport=t) as c:
            return await c.post("http://gw/v1/chat/completions", json={})
    return asyncio.run(go())


class Backoff(unittest.TestCase):
    def test_502_twice_then_ok(self):
        t, slept = transport([502, 502, 200])
        self.assertEqual(get(t).status_code, 200)
        self.assertEqual(t.attempts, 3)
        self.assertEqual(len(slept), 2)
        self.assertAlmostEqual(slept[0], 0.5, delta=0.05)  # 0.5 s +-10%
        self.assertAlmostEqual(slept[1], 1.0, delta=0.1)   # doubled

    def test_gives_up_after_three_retries(self):
        t, slept = transport([502, 502, 502, 502])
        self.assertEqual(get(t).status_code, 502)  # caller turns this into gateway_error
        self.assertEqual(t.attempts, 4)
        self.assertEqual(len(slept), 3)
        self.assertAlmostEqual(slept[2], 2.0, delta=0.2)

    def test_client_errors_are_not_retried(self):
        t, slept = transport([400])
        self.assertEqual(get(t).status_code, 400)
        self.assertEqual((t.attempts, slept), (1, []))

    def test_retry_after_header_wins(self):
        t, slept = transport([429, 200], headers={"retry-after": "3"})
        self.assertEqual(get(t).status_code, 200)
        self.assertEqual(slept, [3.0])

    def test_connection_error_is_retried_then_raised(self):
        t, slept = transport(["conn", 200])
        self.assertEqual(get(t).status_code, 200)
        t, slept = transport(["conn"] * 4)
        with self.assertRaises(httpx.ConnectError):
            get(t)
        self.assertEqual(len(slept), 3)

    def test_delay_is_capped(self):
        self.assertLessEqual(retry.backoff_delay(10, rng=random.Random(1)), retry.MAX_DELAY_S * 1.1)


if __name__ == "__main__":
    unittest.main()
