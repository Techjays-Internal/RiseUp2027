"""H03-T02: retries on the other external calls (decision service, model downloads):
retryable errors only, growing delays, caps."""

from __future__ import annotations

import urllib.error
from pathlib import Path

import httpx
import pytest

from telltale_core.retry import RetryPolicy, fast_policy, is_retryable_network


class Sleeps(list):
    def __call__(self, s: float) -> None:
        self.append(s)


def _client(handler, sleeps: Sleeps):
    from telltale_core.config import DecisionModelConfig
    from telltale_models.client import DecideClient

    return DecideClient(DecisionModelConfig(), transport=httpx.MockTransport(handler), sleep=sleeps)


OK = {"answer": "no", "p_yes": 0.1, "fallback": False}


def test_H03_T02_G1_extra_decision_service_503_retried_with_short_backoff() -> None:
    seen, sleeps = [], Sleeps()

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(1)
        return httpx.Response(503) if len(seen) == 1 else httpx.Response(200, json=OK)

    c = _client(handler, sleeps)
    assert c._post("/decide", {"question": "injection", "context": "x"}) == OK
    assert len(seen) == 2 and len(sleeps) == 1 and 0.05 <= sleeps[0] <= 0.2 * 1.25


def test_H03_T02_B4_extra_decision_service_4xx_not_retried() -> None:
    seen, sleeps = [], Sleeps()

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(1)
        return httpx.Response(403)

    c = _client(handler, sleeps)
    with pytest.raises(httpx.HTTPStatusError):
        c._post("/decide", {"question": "injection", "context": "x"})
    assert len(seen) == 1 and sleeps == []


def test_H03_T02_extra_fast_policy_from_config() -> None:
    from telltale_core.config import load_config

    p = fast_policy(1, load_config(overrides={"harness": {"fast_retry_base_s": 0.01}}))
    assert (p.retries, p.base_s, p.max_s) == (1, 0.01, 0.2)


def test_H03_T02_extra_download_retries_network_errors_not_404(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from telltale_server.demo import model_files

    calls = []

    def flaky(req, timeout):  # noqa: ANN001, ANN202
        calls.append(1)
        raise urllib.error.URLError("connection reset")

    monkeypatch.setattr(model_files.urllib.request, "urlopen", flaky)
    policy = RetryPolicy(retries=2, base_s=0.0, max_s=0.0, total_s=1.0, jitter=False)
    with pytest.raises(urllib.error.URLError):
        model_files._download("https://example.invalid/m.tgz", tmp_path / "m", retry=policy)
    assert len(calls) == 3
    calls.clear()

    def gone(req, timeout):  # noqa: ANN001, ANN202
        calls.append(1)
        raise urllib.error.HTTPError("u", 404, "not found", {}, None)  # type: ignore[arg-type]

    monkeypatch.setattr(model_files.urllib.request, "urlopen", gone)
    with pytest.raises(urllib.error.HTTPError):
        model_files._download("https://example.invalid/m.tgz", tmp_path / "m", retry=policy)
    assert len(calls) == 1


def test_H03_T02_extra_network_classifier() -> None:
    req = httpx.Request("POST", "http://x")
    assert is_retryable_network(httpx.ReadTimeout("t", request=req))
    assert is_retryable_network(httpx.ConnectError("refused", request=req))
    assert is_retryable_network(
        httpx.HTTPStatusError("s", request=req, response=httpx.Response(429, request=req))
    )
    assert not is_retryable_network(
        httpx.HTTPStatusError("s", request=req, response=httpx.Response(401, request=req))
    )
    assert not is_retryable_network(ValueError("bad json"))
