"""M02-T04 — Cassette replay (in-process; the LiteLLM path is in integration tests)."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import httpx
import pytest

from telltale_proxy.cassette import Cassette, CassetteError
from telltale_proxy.serve import main as cli_main
from telltale_proxy.testing import anthropic_body, openai_body


class _NoNetwork(httpx.AsyncBaseTransport):
    """Fails the test if replay ever tries to reach a provider."""

    calls = 0

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        _NoNetwork.calls += 1
        raise AssertionError(f"replay called upstream: {request.url}")


def _record(make_upstream, cassette: Path) -> list:
    up = make_upstream("record", cassette)
    return [
        up.post("/v1/messages", json=anthropic_body("first")),
        up.post("/v1/messages", json=anthropic_body("stream it", stream=True)),
        up.post("/v1/chat/completions", json=openai_body("openai call")),
        up.post("/v1/chat/completions", json=openai_body("openai stream", stream=True)),
    ]


def _calls(up) -> list:
    return [
        up.post("/v1/messages", json=anthropic_body("first")),
        up.post("/v1/messages", json=anthropic_body("stream it", stream=True)),
        up.post("/v1/chat/completions", json=openai_body("openai call")),
        up.post("/v1/chat/completions", json=openai_body("openai stream", stream=True)),
    ]


def test_M02_T04_G1_replay_returns_identical_responses_offline(make_upstream, tmp_path) -> None:
    cassette = tmp_path / "c.jsonl"
    recorded = _record(make_upstream, cassette)
    _NoNetwork.calls = 0
    replay = make_upstream(
        "replay",
        cassette,
        transport=_NoNetwork(),
        provider_keys={"anthropic": None, "openai": None},
    )
    replayed = _calls(replay)
    assert _NoNetwork.calls == 0
    for live, again in zip(recorded, replayed, strict=True):
        assert again.status_code == 200
        assert again.headers["x-telltale-replay"] == "true"
        if live.headers["content-type"].startswith("text/event-stream"):
            assert again.headers["content-type"].startswith("text/event-stream")
            assert again.text == live.text  # same streaming shape, byte for byte
        else:
            assert again.json() == live.json()


def test_M02_T04_G1b_replay_in_offline_subprocess(tmp_path, make_upstream) -> None:
    """Extra: replay works with the public network blocked by the offline guard."""
    cassette = tmp_path / "c.jsonl"
    _record(make_upstream, cassette)
    code = f"""
import json, socket
from starlette.testclient import TestClient
from telltale_proxy import netguard
from telltale_proxy.upstream import UpstreamConfig, create_app
netguard.install()
try:
    socket.create_connection(("1.1.1.1", 443), timeout=1)
    raise SystemExit("public network reachable")
except netguard.OfflineError:
    pass
cfg = UpstreamConfig(mode="replay", cassette={str(cassette)!r},
                     provider_bases={{"anthropic": "https://1.1.1.1", "openai": "https://1.1.1.1"}})
with TestClient(create_app(cfg)) as c:
    r = c.post("/v1/messages", json={anthropic_body("first")!r})
    print(r.status_code, r.json()["content"][0]["text"])
"""
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    assert out.stdout.startswith("200 mock reply to: first")


def test_M02_T04_G2_replay_is_deterministic_across_runs(make_upstream, tmp_path) -> None:
    """Two replay runs give identical responses (span equality is in integration tests)."""
    cassette = tmp_path / "c.jsonl"
    _record(make_upstream, cassette)
    run1 = [r.content for r in _calls(make_upstream("replay", cassette))]
    run2 = [r.content for r in _calls(make_upstream("replay", cassette))]
    assert run1 == run2


def test_M02_T04_B1_unknown_request_strict_404_with_key(make_upstream, tmp_path) -> None:
    cassette = tmp_path / "c.jsonl"
    _record(make_upstream, cassette)
    up = make_upstream("replay", cassette, strict=True)
    resp = up.post("/v1/messages", json=anthropic_body("never recorded"))
    assert resp.status_code == 404
    key = resp.headers["x-telltale-key"]
    assert len(key) == 64
    body = resp.json()
    assert body["type"] == "error" and body["error"]["type"] == "not_found_error"
    assert key in body["error"]["message"]
    resp = up.post("/v1/chat/completions", json=openai_body("never recorded"))
    assert resp.status_code == 404
    assert resp.headers["x-telltale-key"] in resp.json()["error"]["message"]


def test_M02_T04_lenient_nearest_match_by_messages_prefix(make_upstream, tmp_path) -> None:
    """Extra: lenient mode answers with the entry sharing the longest messages prefix."""
    cassette = tmp_path / "c.jsonl"
    up = make_upstream("record", cassette)
    history = [{"role": "user", "content": "step 1"}, {"role": "assistant", "content": "ok"}]
    up.post("/v1/messages", json=anthropic_body("step 1"))
    recorded = up.post("/v1/messages", json=anthropic_body("step 2", history=history)).json()
    lenient = make_upstream("replay", cassette, strict=False)
    drifted = anthropic_body("step 2 (slightly different wording)", history=history)
    resp = lenient.post("/v1/messages", json=drifted)
    assert resp.status_code == 200 and resp.json() == recorded
    other_model = anthropic_body("x", model="claude-other")
    assert lenient.post("/v1/messages", json=other_model).status_code == 404


def test_M02_T04_B2_corrupt_cassette_line_named(tmp_path, make_upstream, capsys) -> None:
    cassette = tmp_path / "c.jsonl"
    _record(make_upstream, cassette)
    lines = cassette.read_text().splitlines()
    lines.insert(3, '{"sha256": "abc", "format": "openai", "request": {}, "respo')
    cassette.write_text("\n".join(lines) + "\n")
    with pytest.raises(CassetteError, match=r"line 4: invalid JSON"):
        Cassette.load(cassette)
    with pytest.raises(CassetteError, match="line 4"):
        make_upstream("replay", cassette)
    assert cli_main(["check", str(cassette)]) == 1
    assert "line 4" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("line", "fragment"),
    [
        ('{"sha256": "k", "format": "openai", "request": {}}', "missing field(s) response"),
        (
            '{"sha256": "k", "format": "openai", "request": {}, "response": {}}',
            "'body' or 'stream'",
        ),
        ("[1, 2]", "expected a JSON object"),
        ('{"telltale_cassette": 9}', "unsupported cassette version"),
    ],
)
def test_M02_T04_B2b_invalid_entries_named(tmp_path, line: str, fragment: str) -> None:
    """Extra: structurally invalid lines are reported with their line number."""
    cassette = tmp_path / "c.jsonl"
    good = {"sha256": "a", "format": "openai", "request": {}, "response": {"body": {}}}
    cassette.write_text(json.dumps(good) + "\n" + line + "\n")
    with pytest.raises(CassetteError, match=f"line 2: .*{re.escape(fragment)}"):
        Cassette.load(cassette)


def test_M02_T04_missing_cassette_is_clear(tmp_path, make_upstream) -> None:
    """Extra: replay without a cassette file fails at start-up with the path."""
    with pytest.raises(CassetteError, match="cassette not found"):
        make_upstream("replay", tmp_path / "nope.jsonl")


def test_M02_T04_repeated_requests_replay_in_recorded_order(make_upstream, tmp_path) -> None:
    """Extra: identical requests recorded by script mode replay as 1st, 2nd, ... occurrence."""
    script = tmp_path / "s" / "script.yaml"
    script.parent.mkdir()
    script.write_text("version: 1\nresponses:\n  - text: one\n  - text: two\n")
    cassette = tmp_path / "s" / "c.jsonl"
    up = make_upstream("script", cassette, script=script)
    same = anthropic_body("poll")
    assert [up.post("/v1/messages", json=same).json()["content"][0]["text"] for _ in "ab"] == [
        "one",
        "two",
    ]
    replay = make_upstream("replay", cassette)
    texts = [replay.post("/v1/messages", json=same).json()["content"][0]["text"] for _ in "abc"]
    assert texts == ["one", "two", "two"]


# --- Extras: start without a cassette, runtime load (orchestrator review, M02-D14) ----------

ADMIN = "sk-admin-test"
AUTH = {"authorization": f"Bearer {ADMIN}"}


@pytest.mark.parametrize("mode", ["replay", "script", "record"])
def test_M02_T04_starts_unloaded_and_answers_clean_error(make_upstream, tmp_path, mode) -> None:
    """Extra: no cassette configured → healthy, model calls get a provider-shaped error."""
    up = make_upstream(mode, None, cassette_dir=tmp_path, admin_key=ADMIN)
    health = up.get("/health").json()
    assert health["status"] == "ok" and health["loaded"] is False
    a = up.post("/v1/messages", json=anthropic_body("hi"))
    assert a.status_code == 400
    assert a.json()["type"] == "error" and "no cassette loaded" in a.json()["error"]["message"]
    assert "/_telltale/load" in a.json()["error"]["message"]
    o = up.post("/v1/chat/completions", json=openai_body("hi"))
    assert o.status_code == 400 and "no cassette loaded" in o.json()["error"]["message"]


def test_M02_T04_runtime_load_replay_cassette(make_upstream, tmp_path) -> None:
    """Extra: POST /_telltale/load swaps in a cassette; replay then answers; state reports it."""
    scen = tmp_path / "scenarios"
    cassette = scen / "demo" / "cassette.jsonl"
    recorded = _record(make_upstream, cassette)
    up = make_upstream("replay", None, cassette_dir=scen, admin_key=ADMIN)
    assert up.post("/_telltale/load", json={"cassette": "demo/cassette.jsonl"}).status_code == 401
    resp = up.post(
        "/_telltale/load", json={"mode": "replay", "cassette": "demo/cassette.jsonl"}, headers=AUTH
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["loaded"] is True and resp.json()["entries"] == 4
    assert up.post("/v1/messages", json=anthropic_body("first")).json() == recorded[0].json()
    state = up.get("/_telltale/state", headers=AUTH).json()
    assert state["mode"] == "replay" and state["cassette"] == str(cassette.resolve())
    assert up.get("/_telltale/state").status_code == 401
    assert up.post("/_telltale/reset", headers=AUTH).status_code == 200


def test_M02_T04_runtime_load_rejects_outside_paths_and_keeps_state(make_upstream, tmp_path):
    """Extra: paths outside proxy.cassette_dir and bad files are rejected; active state kept."""
    scen = tmp_path / "scenarios"
    _record(make_upstream, scen / "demo" / "cassette.jsonl")
    (tmp_path / "outside.jsonl").write_text("{}\n")
    (scen / "bad.jsonl").write_text("not json\n")
    up = make_upstream(
        "replay", scen / "demo" / "cassette.jsonl", cassette_dir=scen, admin_key=ADMIN
    )
    for cassette in ("../outside.jsonl", str(tmp_path / "outside.jsonl"), "/etc/passwd"):
        r = up.post("/_telltale/load", json={"mode": "replay", "cassette": cassette}, headers=AUTH)
        assert r.status_code == 400 and "outside proxy.cassette_dir" in r.json()["error"]
    r = up.post("/_telltale/load", json={"mode": "replay", "cassette": "bad.jsonl"}, headers=AUTH)
    assert r.status_code == 400 and "line 1" in r.json()["error"]
    r = up.post("/_telltale/load", json={"mode": "live"}, headers=AUTH)
    assert r.status_code == 400
    assert up.post("/v1/messages", json=anthropic_body("first")).status_code == 200  # unchanged


def test_M02_T04_runtime_load_script_then_replay(make_upstream, tmp_path) -> None:
    """Extra: load a script (cassette defaults next to it), run it, then load it for replay."""
    scen = tmp_path / "scenarios"
    (scen / "react").mkdir(parents=True)
    (scen / "react" / "script.yaml").write_text("version: 1\nresponses:\n  - text: one\n")
    up = make_upstream("replay", None, cassette_dir=scen, admin_key=ADMIN)
    r = up.post(
        "/_telltale/load", json={"mode": "script", "script": "react/script.yaml"}, headers=AUTH
    )
    assert r.status_code == 200 and r.json()["scripted"] == 1
    first = up.post("/v1/messages", json=anthropic_body("go")).json()
    assert first["content"][0]["text"] == "one"
    r = up.post(
        "/_telltale/load", json={"mode": "replay", "cassette": "react/cassette.jsonl"}, headers=AUTH
    )
    assert r.status_code == 200 and r.json()["complete"] is True
    assert up.post("/v1/messages", json=anthropic_body("go")).json() == first


def test_M02_T04_model_routes_require_internal_key(make_upstream, tmp_path) -> None:
    """Extra: with an internal key set, only LiteLLM (holding it) can use model routes."""
    cassette = tmp_path / "c.jsonl"
    _record(make_upstream, cassette)
    up = make_upstream("replay", cassette, internal_key="tt-up-x")
    assert up.post("/v1/messages", json=anthropic_body("first")).status_code == 401
    ok = up.post("/v1/messages", json=anthropic_body("first"), headers={"x-api-key": "tt-up-x"})
    assert ok.status_code == 200
