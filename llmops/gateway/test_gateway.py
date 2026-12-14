"""Gateway tests: no model, no network. A fake upstream stands in for llama-server and Gemini."""
from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

import gateway as gw

KEY = "test-key-not-a-secret"


def fake_upstream(seen: list[dict]):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/health"):
            return httpx.Response(200, json={"status": "ok"})
        body = json.loads(request.content)
        seen.append({"url": str(request.url), "body": body, "auth": request.headers.get("authorization")})
        if body.get("tools"):
            msg = {"role": "assistant", "content": None, "tool_calls": [{"id": "c1", "type": "function",
                   "function": {"name": body["tools"][0]["function"]["name"], "arguments": '{"q": "acme"}'}}]}
            finish = "tool_calls"
        else:
            msg, finish = {"role": "assistant", "content": "bullish"}, "stop"
        return httpx.Response(200, json={"choices": [{"message": msg, "finish_reason": finish}],
                                         "usage": {"prompt_tokens": 50, "completion_tokens": 2, "total_tokens": 52}})
    return httpx.MockTransport(handler)


@pytest.fixture()
def seen() -> list[dict]:
    return []


def make_client(seen: list[dict], rpm: int = 600, concurrency: int = 4, monkeypatch=None) -> TestClient:
    settings = gw.load_settings(str(Path(__file__).with_name("routes.yaml")))
    settings.keys = {gw.hash_key(KEY): "tests"}
    settings.rpm_per_key = rpm
    for r in settings.routes.values():
        r.max_concurrency = concurrency
    return TestClient(gw.create_app(settings, transport=fake_upstream(seen)))


H = {"authorization": f"Bearer {KEY}"}
CHAT = {"model": "bos-finsent-ft", "messages": [{"role": "user", "content": "Acme beats estimates"}]}
GEM = {"contents": [{"role": "user", "parts": [{"text": "Acme beats estimates"}]}],
       "systemInstruction": {"parts": [{"text": "Label it."}]},
       "generationConfig": {"temperature": 0, "maxOutputTokens": 4}}


# ---------------------------------------------------------------- authentication

def test_no_key_is_refused(seen) -> None:
    c = make_client(seen)
    assert c.post("/v1/chat/completions", json=CHAT).status_code == 401
    assert c.post("/v1beta/models/bos-finsent-ft:generateContent", json=GEM).status_code == 401
    assert not seen, "nothing reached a model"


def test_wrong_key_is_refused(seen) -> None:
    r = make_client(seen).post("/v1/chat/completions", json=CHAT, headers={"authorization": "Bearer nope"})
    assert r.status_code == 401


@pytest.mark.parametrize("how", ["bearer", "goog", "query"])
def test_key_accepted_the_three_ways_clients_send_it(seen, how) -> None:
    c = make_client(seen)
    url = "/v1beta/models/bos-finsent-ft:generateContent"
    kw = {"bearer": {"headers": H}, "goog": {"headers": {"x-goog-api-key": KEY}}, "query": {}}[how]
    if how == "query":
        url += f"?key={KEY}"
    assert c.post(url, json=GEM, **kw).status_code == 200


def test_keys_are_configured_as_hashes_only(monkeypatch) -> None:
    monkeypatch.setenv("GATEWAY_KEYS", f"brain:{gw.hash_key(KEY)}")
    s = gw.load_settings(str(Path(__file__).with_name("routes.yaml")))
    assert KEY not in json.dumps(s.keys) and s.keys[gw.hash_key(KEY)] == "brain"


# ---------------------------------------------------------------- limits

def test_rate_limit_returns_429_with_retry_after(seen) -> None:
    c = make_client(seen, rpm=3)
    codes = [c.post("/v1/chat/completions", json=CHAT, headers=H).status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]
    r = c.post("/v1/chat/completions", json=CHAT, headers=H)
    assert int(r.headers["retry-after"]) >= 1


def test_token_bucket_refills() -> None:
    rl = gw.RateLimiter(rpm=60)
    for _ in range(60):
        assert rl.take("a", now=0.0) == 0
    assert rl.take("a", now=0.0) > 0
    assert rl.take("a", now=1.0) == 0          # one per second comes back
    assert rl.take("b", now=0.0) == 0          # other clients unaffected


def test_unknown_model_is_404_and_never_forwarded(seen) -> None:
    r = make_client(seen).post("/v1/chat/completions", json={**CHAT, "model": "gpt-9"}, headers=H)
    assert r.status_code == 404 and not seen


# ---------------------------------------------------------------- routing and the Gemini format

def test_openai_request_is_routed_to_its_upstream(seen) -> None:
    r = make_client(seen).post("/v1/chat/completions", json=CHAT, headers=H)
    assert r.json()["choices"][0]["message"]["content"] == "bullish"
    assert seen[0]["url"] == "http://llm-ft:8082/v1/chat/completions"
    assert seen[0]["body"]["model"] == "ft"


def test_gemini_request_becomes_openai_and_answer_comes_back_as_gemini(seen) -> None:
    r = make_client(seen).post("/v1beta/models/bos-finsent-base:generateContent", json=GEM, headers=H)
    body = seen[0]["body"]
    assert body["messages"][0] == {"role": "system", "content": "Label it."}
    assert body["messages"][1] == {"role": "user", "content": "Acme beats estimates"}
    assert body["temperature"] == 0 and body["max_tokens"] == 4
    out = r.json()
    assert out["candidates"][0]["content"]["parts"] == [{"text": "bullish"}]
    assert out["candidates"][0]["finishReason"] == "STOP"
    assert out["usageMetadata"] == {"promptTokenCount": 50, "candidatesTokenCount": 2, "totalTokenCount": 52}


def test_stream_endpoint_returns_one_sse_event(seen) -> None:
    r = make_client(seen).post("/v1beta/models/bos-finsent-ft:streamGenerateContent?alt=sse", json=GEM, headers=H)
    assert r.headers["content-type"].startswith("text/event-stream")
    events = [l for l in r.text.splitlines() if l.startswith("data: ")]
    assert len(events) == 1 and json.loads(events[0][6:])["candidates"][0]["content"]["parts"][0]["text"] == "bullish"


def test_gemini_function_calling_round_trip(seen) -> None:
    """The Brain's engines use tools: declarations, the model's call, and the tool's answer."""
    req = {
        "contents": [
            {"role": "user", "parts": [{"text": "What's new at Acme?"}]},
            {"role": "model", "parts": [{"functionCall": {"name": "search_news", "args": {"q": "acme"}}}]},
            {"role": "user", "parts": [{"functionResponse": {"name": "search_news", "response": {"hits": 2}}}]},
        ],
        "tools": [{"functionDeclarations": [{"name": "search_news", "description": "Search news",
                   "parameters": {"type": "OBJECT", "properties": {"q": {"type": "STRING"}}}}]}],
        "toolConfig": {"functionCallingConfig": {"mode": "ANY"}},
    }
    r = make_client(seen).post("/v1beta/models/bos-finsent-ft:generateContent", json=req, headers=H)
    body = seen[0]["body"]
    assert body["tools"][0]["function"]["parameters"] == {"type": "object", "properties": {"q": {"type": "string"}}}
    assert body["tool_choice"] == "required"
    call_id = body["messages"][1]["tool_calls"][0]["id"]
    assert body["messages"][2] == {"role": "tool", "tool_call_id": call_id, "content": '{"hits": 2}'}
    part = r.json()["candidates"][0]["content"]["parts"][0]
    assert part["functionCall"]["name"] == "search_news" and part["functionCall"]["args"] == {"q": "acme"}


def test_hosted_route_gets_its_key_from_the_environment(seen, monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "upstream-test-key")
    make_client(seen).post("/v1/chat/completions", json={**CHAT, "model": "gemini-3.8-flash"}, headers=H)
    assert seen[0]["auth"] == "Bearer upstream-test-key"
    assert seen[0]["url"].startswith("https://generativelanguage.googleapis.com/v1beta/openai/")


def test_self_hosted_routes_never_get_a_key(seen, monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "upstream-test-key")
    make_client(seen).post("/v1/chat/completions", json=CHAT, headers=H)
    assert seen[0]["auth"] is None


# ---------------------------------------------------------------- health and metrics

def test_health_and_ready(seen) -> None:
    c = make_client(seen)
    assert c.get("/health").json() == {"status": "ok"}
    r = c.get("/health/ready")
    assert r.status_code == 200 and r.json()["models"]["bos-finsent-ft"] == "ok"


def test_ready_is_503_when_a_model_is_down(seen) -> None:
    settings = gw.load_settings(str(Path(__file__).with_name("routes.yaml")))
    down = httpx.MockTransport(lambda req: (_ for _ in ()).throw(httpx.ConnectError("down")))
    r = TestClient(gw.create_app(settings, transport=down)).get("/health/ready")
    assert r.status_code == 503 and r.json()["status"] == "degraded"


def test_upstream_down_is_502_and_counted(seen) -> None:
    settings = gw.load_settings(str(Path(__file__).with_name("routes.yaml")))
    settings.keys = {gw.hash_key(KEY): "tests"}
    down = httpx.MockTransport(lambda req: (_ for _ in ()).throw(httpx.ConnectError("down")))
    c = TestClient(gw.create_app(settings, transport=down))
    assert c.post("/v1/chat/completions", json=CHAT, headers=H).status_code == 502
    assert 'gateway_requests_total{api="openai",model="bos-finsent-ft",status="502"}' in c.get("/metrics").text


def test_metrics_record_latency_tokens_and_cost(seen, monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "x")
    c = make_client(seen)
    c.post("/v1/chat/completions", json={**CHAT, "model": "gemini-3.8-flash"}, headers=H)
    m = c.get("/metrics").text
    assert 'gateway_request_seconds_count{api="openai",model="gemini-3.8-flash"}' in m
    assert 'gateway_tokens_total{kind="completion",model="gemini-3.8-flash"}' in m
    # 50 prompt tokens at $0.75/M + 2 completion tokens at $3.75/M
    line = next(l for l in m.splitlines() if l.startswith('gateway_cost_usd_total{model="gemini-3.8-flash"}'))
    assert float(line.split()[-1]) >= (50 * 0.75 + 2 * 3.75) / 1e6 * 0.99


def test_upstream_can_be_overridden_from_the_environment(monkeypatch) -> None:
    monkeypatch.setenv("UPSTREAM_BOS_FINSENT_FT", "http://127.0.0.1:8082/v1")
    s = gw.load_settings(str(Path(__file__).with_name("routes.yaml")))
    assert s.routes["bos-finsent-ft"].upstream == "http://127.0.0.1:8082/v1"
    assert s.routes["bos-finsent-base"].upstream == "http://llm-base:8081/v1"


def test_per_client_rate_limit_override() -> None:
    rl = gw.RateLimiter(rpm=2, overrides={"bench": 100})
    assert [rl.take("brain", now=0.0) == 0 for _ in range(3)] == [True, True, False]
    assert all(rl.take("bench", now=0.0) == 0 for _ in range(50))


# ---------------------------------------------------------------- CloudWatch publishing

class FakeCloudWatch:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def put_metric_data(self, **kw) -> None:
        self.calls.append(kw)


def test_cloudwatch_gets_raw_latencies_per_model_and_overall(seen) -> None:
    cw = FakeCloudWatch()
    settings = gw.load_settings(str(Path(__file__).with_name("routes.yaml")))
    settings.keys = {gw.hash_key(KEY): "tests"}
    settings.cw_namespace, settings.environment = "BOS/ModelGateway", "test-env"
    app = gw.create_app(settings, transport=fake_upstream(seen), cloudwatch=cw)
    with TestClient(app) as c:                       # the context runs startup and shutdown
        for _ in range(3):
            c.post("/v1/chat/completions", json=CHAT, headers=H)
    assert cw.calls and cw.calls[0]["Namespace"] == "BOS/ModelGateway"
    data = [d for call in cw.calls for d in call["MetricData"]]
    per_model = [d for d in data if {"Name": "Model", "Value": "bos-finsent-ft"} in d["Dimensions"]]
    overall = [d for d in data if d["Dimensions"] == [{"Name": "Environment", "Value": "test-env"}]]
    lat = next(d for d in per_model if d["MetricName"] == "Latency")
    assert sum(lat["Counts"]) == 3 and lat["Unit"] == "Milliseconds"
    assert next(d for d in per_model if d["MetricName"] == "Requests")["Value"] == 3
    assert next(d for d in per_model if d["MetricName"] == "PromptTokens")["Value"] == 150
    assert next(d for d in overall if d["MetricName"] == "Requests")["Value"] == 3


def test_more_than_150_distinct_latencies_are_split() -> None:
    p = gw.CloudWatchPublisher("ns", "e", FakeCloudWatch())
    for ms in range(400):
        p.add("m", float(ms), False, 1, 1, 0.0)
    lat = [d for d in p.datums() if d["MetricName"] == "Latency"]
    assert all(len(d["Values"]) <= 150 for d in lat)
    assert sum(sum(d["Counts"]) for d in lat) == 800    # 400 per model + 400 overall


def test_hidden_thinking_tokens_are_counted_as_billed_output(seen, monkeypatch) -> None:
    """Gemini (OpenAI-compatible) reported prompt 35, completion 1, total 47: 11 hidden thinking tokens."""
    monkeypatch.setenv("GEMINI_API_KEY", "x")
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": ":"},
                              "finish_reason": "length"}], "usage": {"prompt_tokens": 35, "completion_tokens": 1, "total_tokens": 47}})
    settings = gw.load_settings(str(Path(__file__).with_name("routes.yaml")))
    settings.keys = {gw.hash_key(KEY): "tests"}
    c = TestClient(gw.create_app(settings, transport=httpx.MockTransport(handler)))
    c.post("/v1/chat/completions", json={**CHAT, "model": "gemini-3.5-flash-lite"}, headers=H)
    m = c.get("/metrics").text
    line = next(l for l in m.splitlines() if l.startswith('gateway_tokens_total{kind="completion",model="gemini-3.5-flash-lite"}'))
    assert float(line.split()[-1]) == 12


def test_key_in_x_goog_header_wins_over_an_unrelated_bearer_token(seen) -> None:
    """Cloud Run: Authorization holds Google's identity token, the gateway key rides in x-goog-api-key."""
    r = make_client(seen).post("/v1beta/models/bos-finsent-ft:generateContent", json=GEM,
                               headers={"authorization": "Bearer google-identity-token", "x-goog-api-key": KEY})
    assert r.status_code == 200
    r = make_client(seen).post("/v1beta/models/bos-finsent-ft:generateContent", json=GEM,
                               headers={"authorization": "Bearer google-identity-token", "x-goog-api-key": "wrong"})
    assert r.status_code == 401


def test_latency_includes_time_waiting_for_a_model_slot(seen) -> None:
    """Week 3 inc-07: under overload the queueing time must show in the latency metric."""
    import asyncio
    settings = gw.load_settings(str(Path(__file__).with_name("routes.yaml")))
    settings.keys = {gw.hash_key(KEY): "tests"}
    route = settings.routes["bos-finsent-ft"]
    app = gw.create_app(settings, transport=fake_upstream(seen))
    metric = gw.LATENCY.labels("bos-finsent-ft", "openai")

    async def scenario() -> float:
        route.sem = asyncio.Semaphore(1)
        await route.sem.acquire()                          # another request holds the only slot...
        asyncio.get_running_loop().call_later(0.5, route.sem.release)   # ...for 0.5 s
        before = metric._sum.get()
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
            r = await c.post("/v1/chat/completions", json=CHAT, headers=H)
        assert r.status_code == 200
        return metric._sum.get() - before
    waited = asyncio.run(scenario())
    assert waited >= 0.45, f"latency {waited:.3f}s left out the 0.5 s spent waiting for a slot"
