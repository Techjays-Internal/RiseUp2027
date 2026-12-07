"""M02-T03/T04 through a real LiteLLM process: record → replay offline, script → replay."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import uuid

import httpx
import openai
import pytest

from telltale_core import schema
from telltale_proxy.testing import anthropic_body, openai_body

pytestmark = pytest.mark.integration
TRACEPARENT = "00-0af7651916cd43dd8448eb211c80319c-b7ad6b7169203331-01"


def _calls(proxy, **headers) -> list:
    return [
        proxy.post("/v1/messages", anthropic_body("replay me"), **headers),
        proxy.post("/v1/messages", anthropic_body("replay stream", stream=True), **headers),
        proxy.post(
            "/v1/chat/completions", openai_body("replay oai", model="gpt-4o-mini"), **headers
        ),
        proxy.post(
            "/v1/chat/completions",
            openai_body("replay oai stream", model="gpt-4o-mini", stream=True),
            **headers,
        ),
    ]


def _comparable(resp) -> object:
    """Response content minus the per-request timestamp LiteLLM stamps on OpenAI chunks."""
    if resp.headers["content-type"].startswith("text/event-stream"):
        out = []
        for line in resp.text.splitlines():
            if line.startswith("data: {"):
                chunk = json.loads(line[6:])
                chunk.pop("created", None)
                out.append(chunk)
            elif line.strip():
                out.append(line)
        return out
    body = resp.json()
    body.pop("created", None)
    return body


def test_M02_T04_G1_replay_identical_offline(start_proxy, via_mock, tmp_path) -> None:
    cassette = tmp_path / "s" / "cassette.jsonl"
    recorder = start_proxy(
        "record", settings={**via_mock["settings"], "cassette": cassette}, env=via_mock["env"]
    )
    recorded = _calls(recorder)
    assert all(r.status_code == 200 for r in recorded)
    recorder.proc.terminate()
    # Replay with the public network blocked, no provider keys, provider URLs unroutable.
    replayer = start_proxy(
        "replay",
        settings={
            "cassette": cassette,
            "anthropic_base": "https://1.1.1.1",
            "openai_base": "https://1.1.1.1/v1",
        },
        offline=True,
    )
    replayed = _calls(replayer)
    assert [r.status_code for r in replayed] == [200, 200, 200, 200]
    for live, again in zip(recorded, replayed, strict=True):
        assert _comparable(again) == _comparable(live)
    assert "offline=True" in replayer.log.read_text()


def _spans_for(collector, session: str, n: int) -> list[dict]:
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        found = [
            s
            for s in collector.spans
            if s["attributes"].get(schema.GEN_AI_CONVERSATION_ID) == session
        ]
        if len(found) >= n:
            return found
        time.sleep(0.05)
    return found


def _content(span: dict) -> dict:
    """Span content minus timestamps, its own random span ID and the per-process
    ``service.instance.id`` the OTel SDK adds to the resource."""
    out = {k: v for k, v in span.items() if k not in ("span_id", "start", "end")}
    out["resource"] = {k: v for k, v in span["resource"].items() if k != "service.instance.id"}
    return out


def test_M02_T04_G2_two_replay_runs_identical_spans(start_proxy, via_mock, collector, tmp_path):
    cassette = tmp_path / "cassette.jsonl"
    recorder = start_proxy(
        "record", settings={**via_mock["settings"], "cassette": cassette}, env=via_mock["env"]
    )
    _calls(recorder)
    runs = []
    for _ in range(2):
        proxy = start_proxy("replay", settings={"cassette": cassette})
        session = "replay-" + uuid.uuid4().hex[:8]
        _calls(proxy, traceparent=TRACEPARENT, **{"X-Session-Id": "same-session"})
        _calls(proxy, **{"X-Session-Id": session})  # marker batch to find this run's spans
        spans = _spans_for(collector, session, 4)
        assert len(spans) == 4
        runs.append(spans)
        proxy.proc.terminate()
    same = [
        s
        for s in collector.spans
        if s["attributes"].get(schema.GEN_AI_CONVERSATION_ID) == "same-session"
    ]
    assert len(same) == 8
    first, second = same[:4], same[4:]
    key = lambda s: s["attributes"][schema.TELLTALE_INPUT]  # noqa: E731
    first, second = sorted(first, key=key), sorted(second, key=key)
    for a, b in zip(first, second, strict=True):
        diff = {
            k: (a["attributes"].get(k), b["attributes"].get(k))
            for k in set(a["attributes"]) | set(b["attributes"])
            if a["attributes"].get(k) != b["attributes"].get(k)
        }
        assert not diff, diff
        ca, cb = _content(a), _content(b)
        top = {k: (ca[k], cb[k]) for k in ca if k != "attributes" and ca[k] != cb[k]}
        assert not top, top
    assert [_content(s) for s in first] == [_content(s) for s in second]
    assert all(s["attributes"][schema.TELLTALE_REPLAY] is True for s in first + second)
    assert all(s["trace_id"] == TRACEPARENT.split("-")[1] for s in first + second)


def test_M02_T04_B1_unknown_request_strict_404_normal_sdk_error(
    start_proxy, via_mock, tmp_path
) -> None:
    cassette = tmp_path / "cassette.jsonl"
    recorder = start_proxy(
        "record", settings={**via_mock["settings"], "cassette": cassette}, env=via_mock["env"]
    )
    _calls(recorder)
    proxy = start_proxy("replay", settings={"cassette": cassette, "strict": "true"})
    client = openai.OpenAI(base_url=f"{proxy.url}/v1", api_key=proxy.key, max_retries=0)
    with pytest.raises(openai.NotFoundError) as exc:
        client.chat.completions.create(
            model="gpt-4o-mini", messages=[{"role": "user", "content": "never recorded"}]
        )
    assert exc.value.status_code == 404
    assert "no cassette entry for request key" in str(exc.value)
    resp = proxy.post("/v1/messages", anthropic_body("never recorded either"))
    assert resp.status_code == 404
    assert resp.json()["error"]["type"] == "not_found_error"
    assert "request key" in resp.json()["error"]["message"]
    # The route is not cooled down: known requests still replay afterwards.
    assert proxy.post("/v1/messages", anthropic_body("replay me")).status_code == 200


def test_M02_T04_B2_corrupt_cassette_serve_fails_naming_line(tmp_path) -> None:
    cassette = tmp_path / "cassette.jsonl"
    cassette.write_text('{"telltale_cassette": 1, "complete": true}\n{"sha256": broken\n')
    env = {k: v for k, v in os.environ.items() if not k.startswith("TELLTALE")}
    env["TELLTALE__PROXY__MASTER_KEY"] = "sk-test-only"
    out = subprocess.run(
        [
            sys.executable,
            "-m",
            "telltale_proxy",
            "serve",
            "--set",
            "proxy.mode=replay",
            "--set",
            f"proxy.cassette={cassette}",
        ],
        env=env,
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert out.returncode == 2
    assert "line 2: invalid JSON" in out.stderr


def test_M02_T03_G3_script_mode_through_litellm_then_replay(start_proxy, tmp_path) -> None:
    """Extra: script mode via LiteLLM (no API key), then the cassette replays identically."""
    script = tmp_path / "react" / "script.yaml"
    script.parent.mkdir()
    script.write_text(
        "version: 1\nscenario: react-demo\nresponses:\n"
        "  - text: thinking\n    tool_calls: [{name: search, input: {q: docs}}]\n"
        "  - text: done\n"
    )
    cassette = tmp_path / "react" / "cassette.jsonl"
    scripted = start_proxy("script", settings={"cassette": cassette, "script": script})
    history = [{"role": "user", "content": "go"}, {"role": "assistant", "content": "thinking"}]
    first = scripted.post("/v1/messages", anthropic_body("go"))
    second = scripted.post("/v1/messages", anthropic_body("next", history=history))
    assert first.json()["content"][1]["name"] == "search"
    assert second.json()["content"][0]["text"] == "done"
    third = scripted.post("/v1/messages", anthropic_body("extra", history=history * 2))
    assert third.status_code == 400 and "react-demo" in third.text and "request 3" in third.text
    scripted.proc.terminate()
    # The over-run marked the cassette incomplete; a clean run makes it complete.
    clean = start_proxy("script", settings={"cassette": cassette, "script": script})
    clean.post("/v1/messages", anthropic_body("go"))
    clean.post("/v1/messages", anthropic_body("next", history=history))
    clean.proc.terminate()
    replay = start_proxy("replay", settings={"cassette": cassette}, offline=True)
    assert replay.post("/v1/messages", anthropic_body("go")).json() == first.json()
    again = replay.post("/v1/messages", anthropic_body("next", history=history))
    assert again.json() == second.json()


def test_M02_T04_unloaded_start_then_runtime_load(start_proxy, via_mock, collector, tmp_path):
    """Extra: the proxy starts healthy with no cassette (make up), answers a clean error,
    then a runtime load switches it to replay; spans follow the switch."""
    scen = tmp_path / "scenarios"
    cassette = scen / "demo" / "cassette.jsonl"
    recorder = start_proxy(
        "record", settings={**via_mock["settings"], "cassette": cassette}, env=via_mock["env"]
    )
    recorded = recorder.post("/v1/messages", anthropic_body("replay me"))
    recorder.proc.terminate()

    proxy = start_proxy("record", settings={"cassette_dir": scen})  # nothing loaded
    session = "load-" + uuid.uuid4().hex[:8]
    for path, body in (
        ("/v1/messages", anthropic_body("replay me")),
        ("/v1/chat/completions", openai_body("x", model="gpt-4o-mini")),
    ):
        miss = proxy.post(path, body)
        assert miss.status_code == 400 and "no cassette loaded" in miss.text
    admin = f"http://127.0.0.1:{proxy.upstream_port}/_telltale"
    assert httpx.post(f"{admin}/load", json={"cassette": "demo/cassette.jsonl"}).status_code == 401
    auth = {"authorization": f"Bearer {proxy.key}"}
    loaded = httpx.post(
        f"{admin}/load", json={"mode": "replay", "cassette": "demo/cassette.jsonl"}, headers=auth
    )
    assert loaded.status_code == 200, loaded.text
    again = proxy.post("/v1/messages", anthropic_body("replay me"), **{"X-Session-Id": session})
    assert again.status_code == 200 and again.json() == recorded.json()
    (span,) = _spans_for(collector, session, 1)
    assert span["attributes"][schema.TELLTALE_REPLAY] is True  # started in record mode
    state = httpx.get(f"{admin}/state", headers=auth).json()
    assert state["mode"] == "replay" and state["entries"] == 1
    # Model routes on the upstream can't be used around LiteLLM.
    direct = httpx.post(f"http://127.0.0.1:{proxy.upstream_port}/v1/messages", json={})
    assert direct.status_code == 401
