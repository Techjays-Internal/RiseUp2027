"""Gemini backend of score.py: request shape, token accounting, key handling. No network (urlopen is faked)."""
import io
import json
import sys
import urllib.error
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import score  # noqa: E402
from common import SYSTEM  # noqa: E402

FAKE_KEY = "fake-key-for-tests"
REPLY = {"candidates": [{"content": {"parts": [{"text": "thinking…", "thought": True}, {"text": "Bullish"}]},
                         "finishReason": "STOP"}],
         "usageMetadata": {"promptTokenCount": 40, "candidatesTokenCount": 2, "thoughtsTokenCount": 25}}


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_body_maps_roles_system_and_thinking_level():
    g = score.Gemini("gemini-3.8-flash", 512, FAKE_KEY, "low")
    b = g.body(score.build_messages("Stocks fall", [("Shares jump", "bullish")]))
    assert b["systemInstruction"]["parts"][0]["text"] == SYSTEM
    assert [c["role"] for c in b["contents"]] == ["user", "model", "user"]
    assert b["contents"][-1]["parts"][0]["text"] == "Stocks fall"
    assert b["generationConfig"] == {"temperature": 0, "maxOutputTokens": 512, "thinkingConfig": {"thinkingLevel": "low"}}
    assert "thinkingConfig" not in score.Gemini("m", 5, FAKE_KEY).body([{"role": "user", "content": "x"}])["generationConfig"]


def test_parse_counts_thinking_as_billed_output_and_skips_thought_text():
    r = score.Gemini.parse(REPLY)
    assert r["answer"] == "Bullish"
    assert (r["input_tokens"], r["output_tokens"], r["thinking_tokens"]) == (40, 27, 25)
    assert r["finish_reason"] == "STOP"


def test_parse_tolerates_an_empty_reply():
    r = score.Gemini.parse({})
    assert r["answer"] == "" and r["output_tokens"] == 0


def test_key_is_sent_in_a_header_not_the_url(monkeypatch):
    seen = {}

    def fake_urlopen(req, timeout):
        seen["url"], seen["key"] = req.full_url, req.get_header("X-goog-api-key")
        return FakeResp(json.dumps(REPLY).encode())

    monkeypatch.setattr(score.urllib.request, "urlopen", fake_urlopen)
    out = score.Gemini("gemini-3.8-flash", 512, FAKE_KEY, "low")([{"role": "user", "content": "x"}])
    assert out["answer"] == "Bullish" and out["latency_ms"] >= 0
    assert seen["key"] == FAKE_KEY and FAKE_KEY not in seen["url"]
    assert seen["url"].endswith("/models/gemini-3.8-flash:generateContent")


def test_bad_request_fails_fast_without_retrying(monkeypatch):
    calls = []

    def fake_urlopen(req, timeout):
        calls.append(1)
        raise urllib.error.HTTPError(req.full_url, 400, "Bad Request", {}, io.BytesIO(b'{"error":"level not supported"}'))

    monkeypatch.setattr(score.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(score.time, "sleep", lambda s: None)
    with pytest.raises(RuntimeError, match="HTTP 400"):
        score.Gemini("m", 5, FAKE_KEY)([{"role": "user", "content": "x"}])
    assert len(calls) == 1


def test_transient_errors_are_retried_and_the_key_is_never_in_the_error(monkeypatch):
    calls = []

    def fake_urlopen(req, timeout):
        calls.append(1)
        raise OSError(f"connection reset while sending {FAKE_KEY}")

    monkeypatch.setattr(score.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(score.time, "sleep", lambda s: None)
    with pytest.raises(RuntimeError) as e:
        score.Gemini("m", 5, FAKE_KEY)([{"role": "user", "content": "x"}])
    assert len(calls) == 6 and FAKE_KEY not in str(e.value)


def test_missing_key_stops_before_any_call():
    with pytest.raises(SystemExit):
        score.Gemini("m", 5, "")
