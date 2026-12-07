"""M02-T01 — Proxy service: real LiteLLM process → Telltale upstream → mock provider."""

from __future__ import annotations

import time
from pathlib import Path

import httpx
import pytest
import yaml

from telltale_proxy.mock_upstream import build_response
from telltale_proxy.serve import default_template, render_template
from telltale_proxy.testing import anthropic_body, openai_body

pytestmark = pytest.mark.integration


def test_M02_T01_G1_openai_request_reaches_mock_and_returns_unchanged(
    start_proxy, via_mock, mock_provider
) -> None:
    proxy = start_proxy("live", **via_mock)
    before = len(mock_provider.app.state.requests)
    body = openai_body("hello through the proxy", model="gpt-4o-mini")
    resp = proxy.post("/v1/chat/completions", body)
    assert resp.status_code == 200, resp.text
    got = resp.json()
    expected = build_response("openai", {**body, "stream": False})
    assert got["id"] == expected["id"]
    assert got["choices"][0]["message"]["content"] == expected["choices"][0]["message"]["content"]
    assert got["choices"][0]["finish_reason"] == expected["choices"][0]["finish_reason"]
    for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
        assert got["usage"][k] == expected["usage"][k]
    received = mock_provider.app.state.requests[before:]
    assert len(received) == 1
    assert received[0]["path"] == "/v1/chat/completions"
    assert received[0]["body"]["messages"] == body["messages"]
    assert received[0]["body"]["model"] == "gpt-4o-mini"


def test_M02_T01_G2_anthropic_request_reaches_mock_and_returns_unchanged(
    start_proxy, via_mock, mock_provider
) -> None:
    proxy = start_proxy("live", **via_mock)
    before = len(mock_provider.app.state.requests)
    body = anthropic_body("hello anthropic")
    resp = proxy.post("/v1/messages", body)
    assert resp.status_code == 200, resp.text
    expected = build_response("anthropic", {**body, "stream": False})
    got = resp.json()
    for k in ("id", "type", "role", "content", "stop_reason", "usage"):
        assert got[k] == expected[k], k
    received = mock_provider.app.state.requests[before:]
    assert len(received) == 1 and received[0]["path"] == "/v1/messages"
    assert received[0]["body"]["messages"] == body["messages"]
    assert received[0]["headers"]["x-api-key"] == "mock-anthropic-key"  # real key added upstream
    # Streaming passes through too.
    stream = proxy.post("/v1/messages", anthropic_body("stream please", stream=True))
    assert stream.status_code == 200 and "event: message_stop" in stream.text


def test_M02_T01_B1_missing_upstream_key_clear_401(start_proxy, via_mock) -> None:
    proxy = start_proxy("live", settings=via_mock["settings"])  # no provider keys
    for path, body in (
        ("/v1/messages", anthropic_body("hi")),
        ("/v1/chat/completions", openai_body("hi", model="gpt-4o-mini")),
    ):
        resp = proxy.post(path, body)
        assert resp.status_code == 401, resp.text
        assert "no upstream API key" in resp.text
        assert ("ANTHROPIC_API_KEY" if "messages" in path else "OPENAI_API_KEY") in resp.text
    assert proxy.proc.poll() is None  # still running
    assert httpx.get(f"{proxy.url}/health/liveliness", timeout=2).status_code == 200


def test_M02_T01_B2_upstream_timeout_errors_within_configured_timeout(
    start_proxy, via_mock, mock_provider
) -> None:
    timeout_s, upstream_delay_s = 1.0, 4.0
    settings = {**via_mock["settings"], "timeout_s": str(timeout_s)}
    proxy = start_proxy("live", settings=settings, env=via_mock["env"])
    cases = (
        ("/v1/messages", anthropic_body("slow")),
        ("/v1/chat/completions", openai_body("slow", model="gpt-4o-mini")),
    )
    # The proxy's own overhead on this machine (fast upstream), measured per route, so the
    # bound below doesn't depend on machine speed (D-09; CI runners are slower than laptops).
    overhead = {}
    for path, body in cases:
        start = time.monotonic()
        assert proxy.post(path, body, timeout=10).status_code == 200
        overhead[path] = time.monotonic() - start
    mock_provider.app.state.delay_s = upstream_delay_s
    try:
        for path, body in cases:
            start = time.monotonic()
            resp = proxy.post(path, body, timeout=10)
            elapsed = time.monotonic() - start
            assert resp.status_code >= 400
            assert f"timed out after {timeout_s}s" in resp.text
            bound = timeout_s + max(1.0, 2 * overhead[path])
            assert elapsed < bound, f"took {elapsed:.2f}s (bound {bound:.2f}s)"
            # The timeout is really enforced: the proxy gave up well before the upstream.
            assert elapsed < upstream_delay_s - 1.0, f"took {elapsed:.2f}s"
    finally:
        mock_provider.app.state.delay_s = 0.0
    assert proxy.proc.poll() is None


def test_M02_T01_config_routes_models_from_env(tmp_path: Path) -> None:
    """Extra: config.yaml model aliases and upstream model ids come from env."""
    text = render_template(
        default_template().read_text(),
        {
            "TELLTALE_PROXY_ANTHROPIC_MODEL": "claude-demo",
            "TELLTALE_PROXY_ANTHROPIC_UPSTREAM_MODEL": "claude-real-id",
        },
    )
    cfg = yaml.safe_load(text)
    routes = {m["model_name"]: m["litellm_params"]["model"] for m in cfg["model_list"]}
    assert routes["claude-demo"] == "anthropic/claude-real-id"
    assert routes["gpt-default"] == "openai/gpt-default"  # defaults when env unset
    assert cfg["litellm_settings"]["callbacks"] == "telltale_proxy.callback.proxy_handler_instance"
    assert cfg["router_settings"]["disable_cooldowns"] is True


def test_M02_T01_master_key_required(tmp_path: Path) -> None:
    """Extra: serve refuses to start without a master key (callers authenticate with it)."""
    import os
    import subprocess
    import sys

    env = {k: v for k, v in os.environ.items() if not k.startswith(("TELLTALE", "LITELLM"))}
    out = subprocess.run(
        [sys.executable, "-m", "telltale_proxy", "serve", "--set", "proxy.mode=live"],
        env=env,
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert out.returncode == 2
    assert "TELLTALE__PROXY__MASTER_KEY" in out.stderr
