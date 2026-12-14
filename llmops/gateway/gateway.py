"""BOS model gateway: one front door to self-hosted and hosted models.

What it does (patterns taken from LiteLLM proxy and vLLM production-stack, LEARNINGS.md):
  - routes by model name to an upstream that speaks OpenAI chat completions
    (llama.cpp's llama-server for our models, Google's OpenAI-compatible endpoint for Gemini)
  - speaks the Gemini API too (generateContent, streamGenerateContent), so BOS's Brain can use a
    self-hosted model by changing only GOOGLE_GEMINI_BASE_URL (DECISIONS.md D24)
  - authentication: per-client keys, stored as SHA-256 hashes; sent as a Bearer token,
    x-goog-api-key (what the Gemini SDK sends) or ?key=
  - rate limits: requests per minute per key, and a concurrency cap per model so a CPU model
    queues politely (429 + Retry-After) instead of timing everyone out
  - health: /health (the gateway is up) and /health/ready (every upstream answers)
  - metrics per request: latency, tokens, errors and cost, on /metrics (Prometheus) and, when
    CLOUDWATCH_NAMESPACE is set, published to CloudWatch once a minute (the dashboard and alarms
    read those; raw latency values, so CloudWatch's p50/p95 are exact)

Configuration: routes.yaml (models, upstreams, limits, prices) and environment variables
(GATEWAY_KEYS, upstream keys). No key is ever logged.
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import os
import time
import uuid
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
import yaml
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

log = logging.getLogger("gateway")

REQUESTS = Counter("gateway_requests_total", "Requests by model, API format and status", ["model", "api", "status"])
LATENCY = Histogram("gateway_request_seconds", "End-to-end request latency", ["model", "api"],
                    buckets=(0.05, 0.1, 0.25, 0.5, 1, 2, 4, 8, 16, 32, 64))
TOKENS = Counter("gateway_tokens_total", "Tokens by model and kind (prompt, completion)", ["model", "kind"])
COST = Counter("gateway_cost_usd_total", "Estimated spend in USD (hosted models: token prices)", ["model"])
INFLIGHT = Gauge("gateway_inflight_requests", "Requests being served now", ["model"])
REJECTED = Counter("gateway_rejected_total", "Requests refused before reaching a model", ["reason"])


# ---------------------------------------------------------------- configuration

@dataclass
class Route:
    name: str
    upstream: str                      # base URL of an OpenAI-compatible server
    upstream_model: str                # model name the upstream expects
    max_concurrency: int = 4
    timeout_s: float = 60.0
    api_key_env: str | None = None     # env var holding the upstream's key (hosted models only)
    price_in_per_mtok: float = 0.0     # USD per million prompt tokens (hosted); 0 for self-hosted
    price_out_per_mtok: float = 0.0
    health_path: str | None = "/health"
    sem: asyncio.Semaphore = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self.sem = asyncio.Semaphore(self.max_concurrency)

    def cost(self, prompt: int, completion: int) -> float:
        return (prompt * self.price_in_per_mtok + completion * self.price_out_per_mtok) / 1e6


@dataclass
class Settings:
    routes: dict[str, Route]
    keys: dict[str, str]               # sha256 hex of key -> client name
    rpm_per_key: int = 120
    client_rpm: dict[str, int] = field(default_factory=dict)   # per-client overrides
    cw_namespace: str | None = None    # e.g. BOS/ModelGateway; None: no CloudWatch publishing
    environment: str = "local"


def load_settings(path: str | None = None) -> Settings:
    cfg = yaml.safe_load(Path(path or os.environ.get("GATEWAY_CONFIG", "routes.yaml")).read_text())
    routes = {name: Route(name=name, **r) for name, r in cfg["models"].items()}
    # UPSTREAM_BOS_FINSENT_FT=http://127.0.0.1:8082/v1 overrides a route's upstream (the serving
    # host runs the gateway on the host network, where the models are on 127.0.0.1).
    for name, route in routes.items():
        override = os.environ.get("UPSTREAM_" + "".join(c if c.isalnum() else "_" for c in name.upper()))
        if override:
            route.upstream = override
    keys: dict[str, str] = {}
    # GATEWAY_KEYS="client1:sha256hex,client2:sha256hex" (hashes only, so the env never holds a key)
    for item in filter(None, os.environ.get("GATEWAY_KEYS", "").split(",")):
        client, _, digest = item.strip().partition(":")
        keys[digest.lower()] = client
    return Settings(routes=routes, keys=keys, rpm_per_key=int(cfg.get("rpm_per_key", 120)),
                    client_rpm={k: int(v) for k, v in (cfg.get("client_rpm") or {}).items()},
                    cw_namespace=os.environ.get("CLOUDWATCH_NAMESPACE") or None,
                    environment=os.environ.get("GATEWAY_ENV", "local"))


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


# ---------------------------------------------------------------- limits

class RateLimiter:
    """Token bucket per client: rpm requests per minute, bursts up to rpm."""

    def __init__(self, rpm: int, overrides: dict[str, int] | None = None) -> None:
        self.rpm = rpm
        self.overrides = overrides or {}
        self.buckets: dict[str, tuple[float, float]] = {}

    def limit(self, client: str) -> int:
        return self.overrides.get(client, self.rpm)

    def take(self, client: str, now: float | None = None) -> float:
        """0 if allowed, else seconds to wait."""
        now = time.monotonic() if now is None else now
        rpm = self.limit(client)
        tokens, last = self.buckets.get(client, (float(rpm), now))
        tokens = min(float(rpm), tokens + (now - last) * rpm / 60.0)
        if tokens >= 1:
            self.buckets[client] = (tokens - 1, now)
            return 0.0
        self.buckets[client] = (tokens, now)
        return (1 - tokens) * 60.0 / rpm


# ---------------------------------------------------------------- Gemini <-> OpenAI translation

def _lower_types(schema: Any) -> Any:
    """Gemini schemas may use OBJECT/STRING; OpenAI-style JSON Schema wants object/string."""
    if isinstance(schema, dict):
        return {k: (v.lower() if k == "type" and isinstance(v, str) else _lower_types(v)) for k, v in schema.items()}
    if isinstance(schema, list):
        return [_lower_types(x) for x in schema]
    return schema


def gemini_to_openai(body: dict[str, Any], upstream_model: str) -> dict[str, Any]:
    messages: list[dict[str, Any]] = []
    sys_parts = (body.get("systemInstruction") or body.get("system_instruction") or {}).get("parts", [])
    if sys_text := "".join(p.get("text", "") for p in sys_parts):
        messages.append({"role": "system", "content": sys_text})
    pending_calls: list[tuple[str, str]] = []          # (name, call id) waiting for a functionResponse
    for turn in body.get("contents", []):
        role = turn.get("role", "user")
        parts = turn.get("parts", [])
        text = "".join(p.get("text", "") for p in parts if "text" in p)
        calls = [p.get("functionCall") or p.get("function_call") for p in parts
                 if "functionCall" in p or "function_call" in p]
        responses = [p.get("functionResponse") or p.get("function_response") for p in parts
                     if "functionResponse" in p or "function_response" in p]
        if role == "model":
            msg: dict[str, Any] = {"role": "assistant", "content": text or None}
            if calls:
                msg["tool_calls"] = []
                for c in calls:
                    cid = c.get("id") or f"call_{uuid.uuid4().hex[:12]}"
                    pending_calls.append((c["name"], cid))
                    msg["tool_calls"].append({"id": cid, "type": "function", "function": {
                        "name": c["name"], "arguments": json.dumps(c.get("args") or {})}})
            messages.append(msg)
        elif responses:
            for r in responses:
                cid = r.get("id") or next((i for n, i in pending_calls if n == r["name"]), f"call_{r['name']}")
                pending_calls = [(n, i) for n, i in pending_calls if i != cid]
                messages.append({"role": "tool", "tool_call_id": cid, "content": json.dumps(r.get("response", {}))})
            if text:
                messages.append({"role": "user", "content": text})
        else:
            messages.append({"role": "user", "content": text})

    out: dict[str, Any] = {"model": upstream_model, "messages": messages}
    gc = body.get("generationConfig") or body.get("generation_config") or {}
    for g, o in (("temperature", "temperature"), ("topP", "top_p"), ("maxOutputTokens", "max_tokens"),
                 ("stopSequences", "stop"), ("seed", "seed")):
        if g in gc:
            out[o] = gc[g]
    if gc.get("responseMimeType") == "application/json":
        out["response_format"] = {"type": "json_object"}
    tools = [{"type": "function", "function": {
        "name": f["name"], "description": f.get("description", ""),
        "parameters": _lower_types(f.get("parameters") or f.get("parametersJsonSchema") or {"type": "object", "properties": {}})}}
        for t in body.get("tools", []) for f in (t.get("functionDeclarations") or t.get("function_declarations") or [])]
    if tools:
        out["tools"] = tools
        mode = ((body.get("toolConfig") or {}).get("functionCallingConfig") or {}).get("mode", "AUTO").upper()
        out["tool_choice"] = {"ANY": "required", "NONE": "none"}.get(mode, "auto")
    return out


def openai_to_gemini(resp: dict[str, Any], model: str) -> dict[str, Any]:
    choice = (resp.get("choices") or [{}])[0]
    msg = choice.get("message") or {}
    parts: list[dict[str, Any]] = []
    if msg.get("content"):
        parts.append({"text": msg["content"]})
    for tc in msg.get("tool_calls") or []:
        fn = tc.get("function", {})
        try:
            args = json.loads(fn.get("arguments") or "{}")
        except json.JSONDecodeError:
            args = {"_raw": fn.get("arguments")}
        parts.append({"functionCall": {"id": tc.get("id"), "name": fn.get("name"), "args": args}})
    finish = {"stop": "STOP", "tool_calls": "STOP", "length": "MAX_TOKENS",
              "content_filter": "SAFETY"}.get(choice.get("finish_reason") or "stop", "OTHER")
    usage = resp.get("usage") or {}
    return {
        "candidates": [{"content": {"role": "model", "parts": parts or [{"text": ""}]},
                        "finishReason": finish, "index": 0}],
        "usageMetadata": {"promptTokenCount": usage.get("prompt_tokens", 0),
                          "candidatesTokenCount": usage.get("completion_tokens", 0),
                          "totalTokenCount": usage.get("total_tokens", 0)},
        "modelVersion": model,
    }


def gemini_error(status: int, message: str) -> JSONResponse:
    names = {400: "INVALID_ARGUMENT", 401: "UNAUTHENTICATED", 404: "NOT_FOUND", 429: "RESOURCE_EXHAUSTED",
             502: "UNAVAILABLE", 503: "UNAVAILABLE", 504: "DEADLINE_EXCEEDED"}
    return JSONResponse({"error": {"code": status, "message": message, "status": names.get(status, "INTERNAL")}},
                        status_code=status)


def openai_error(status: int, message: str) -> JSONResponse:
    return JSONResponse({"error": {"message": message, "type": "gateway_error", "code": status}}, status_code=status)


# ---------------------------------------------------------------- CloudWatch

class CloudWatchPublisher:
    """Collects per-request numbers and sends them to CloudWatch once a minute (PutMetricData).

    Latency goes as raw values (Values/Counts, rounded to 1 ms), so CloudWatch computes exact
    percentiles; the rest as sums. Dimensions [Environment, Model] and [Environment], as the
    aws-llm-dashboard module expects. `client` is anything with put_metric_data (boto3 in
    production, a fake in tests).
    """

    METRICS = (("Requests", "Count"), ("Errors", "Count"), ("PromptTokens", "Count"),
               ("CompletionTokens", "Count"), ("CostUSD", "None"))

    def __init__(self, namespace: str, environment: str, client: Any) -> None:
        self.namespace, self.environment, self.client = namespace, environment, client
        self.buf: dict[str, dict[str, Any]] = {}

    def add(self, model: str, latency_ms: float, error: bool, prompt: int, completion: int, cost: float) -> None:
        b = self.buf.setdefault(model, {"Latency": {}, "Requests": 0, "Errors": 0, "PromptTokens": 0,
                                        "CompletionTokens": 0, "CostUSD": 0.0})
        v = float(round(latency_ms))
        b["Latency"][v] = b["Latency"].get(v, 0) + 1
        b["Requests"] += 1
        b["Errors"] += int(error)
        b["PromptTokens"] += prompt
        b["CompletionTokens"] += completion
        b["CostUSD"] += cost

    def datums(self) -> list[dict[str, Any]]:
        buf, self.buf = self.buf, {}
        out: list[dict[str, Any]] = []
        for dims in ("model", "env"):
            totals: dict[str, Any] = {}
            for model, b in buf.items():
                if dims == "env":                               # fold every model into [Environment]
                    for k, v in b.items():
                        if k == "Latency":
                            lat = totals.setdefault("Latency", {})
                            for val, n in v.items():
                                lat[val] = lat.get(val, 0) + n
                        else:
                            totals[k] = totals.get(k, 0) + v
                    continue
                out += self._datums(b, [{"Name": "Environment", "Value": self.environment},
                                        {"Name": "Model", "Value": model}])
            if dims == "env" and totals:
                out += self._datums(totals, [{"Name": "Environment", "Value": self.environment}])
        return out

    def _datums(self, b: dict[str, Any], dims: list[dict[str, str]]) -> list[dict[str, Any]]:
        out = []
        items = sorted(b["Latency"].items())
        for i in range(0, len(items), 150):                     # PutMetricData: 150 values per datum
            chunk = items[i:i + 150]
            out.append({"MetricName": "Latency", "Dimensions": dims, "Unit": "Milliseconds",
                        "Values": [v for v, _ in chunk], "Counts": [float(n) for _, n in chunk]})
        out += [{"MetricName": name, "Dimensions": dims, "Unit": unit, "Value": float(b[name])}
                for name, unit in self.METRICS]
        return out

    def flush(self) -> int:
        data = self.datums()
        for i in range(0, len(data), 500):                      # PutMetricData: 1,000 datums per call
            self.client.put_metric_data(Namespace=self.namespace, MetricData=data[i:i + 500])
        return len(data)


# ---------------------------------------------------------------- the app

def create_app(settings: Settings | None = None, transport: httpx.AsyncBaseTransport | None = None,
               cloudwatch: Any = None) -> FastAPI:
    settings = settings or load_settings()
    limiter = RateLimiter(settings.rpm_per_key, settings.client_rpm)
    client = httpx.AsyncClient(transport=transport, timeout=None)
    publisher = None
    if settings.cw_namespace:
        if cloudwatch is None:
            import boto3  # only on hosts that publish; region and credentials from the instance role
            cloudwatch = boto3.client("cloudwatch")
        publisher = CloudWatchPublisher(settings.cw_namespace, settings.environment, cloudwatch)

    async def publish_forever() -> None:
        while True:
            await asyncio.sleep(60)
            try:
                await asyncio.get_running_loop().run_in_executor(None, publisher.flush)
            except Exception as e:  # noqa: BLE001 - metrics must never take the gateway down
                log.warning(json.dumps({"cloudwatch_publish_failed": type(e).__name__}))

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        task = asyncio.create_task(publish_forever()) if publisher else None
        yield
        if task:
            task.cancel()
        if publisher:
            publisher.flush()
        await client.aclose()

    app = FastAPI(title="BOS model gateway", docs_url=None, redoc_url=None, lifespan=lifespan)

    def authenticate(request: Request) -> str | None:
        # Every place a client may send its key. On Cloud Run the Authorization header carries
        # Google's identity token (for IAM), so the key then comes as x-goog-api-key: check all.
        auth = request.headers.get("authorization", "")
        candidates = [auth[7:] if auth.lower().startswith("bearer ") else None,
                      request.headers.get("x-goog-api-key"), request.query_params.get("key")]
        for key in filter(None, candidates):
            digest = hash_key(key)
            for known, client_name in settings.keys.items():
                if hmac.compare_digest(known, digest):
                    return client_name
        return None

    def emit(model: str, api: str, client_name: str, status: int, seconds: float,
             prompt: int, completion: int, cost: float) -> None:
        REQUESTS.labels(model, api, str(status)).inc()
        LATENCY.labels(model, api).observe(seconds)
        TOKENS.labels(model, "prompt").inc(prompt)
        TOKENS.labels(model, "completion").inc(completion)
        COST.labels(model).inc(cost)
        record = {"model": model, "api": api, "client": client_name, "status": status,
                  "latency_ms": round(seconds * 1000, 1), "prompt_tokens": prompt,
                  "completion_tokens": completion, "cost_usd": round(cost, 8)}
        log.info(json.dumps(record))
        if publisher:
            publisher.add(model, record["latency_ms"], status >= 500, prompt, completion, cost)

    async def call(route: Route, payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        headers = {"content-type": "application/json"}
        if route.api_key_env:
            headers["authorization"] = f"Bearer {os.environ.get(route.api_key_env, '')}"
        try:
            r = await client.post(f"{route.upstream.rstrip('/')}/chat/completions", json=payload,
                                  headers=headers, timeout=route.timeout_s)
        except httpx.TimeoutException:
            return 504, {"error": f"{route.name} timed out after {route.timeout_s}s"}
        except httpx.HTTPError as e:
            return 502, {"error": f"{route.name} unreachable: {type(e).__name__}"}
        try:
            data = r.json()
        except ValueError:
            data = {"error": r.text[:300]}
        return r.status_code, data

    async def serve(request: Request, model: str, api: str, payload_fn, reply_fn, error_fn) -> Response:
        # The clock starts when the request arrives, so time spent queueing for a model slot counts.
        # (It used to start after the slot was granted: under overload the latency metric and the p95
        # alarm saw nothing. Found by the Week 3 incident library, inc-07.)
        arrived = time.perf_counter()
        client_name = authenticate(request)
        if client_name is None:
            REJECTED.labels("auth").inc()
            return error_fn(401, "missing or unknown API key")
        wait = limiter.take(client_name)
        if wait:
            REJECTED.labels("rate_limit").inc()
            resp = error_fn(429, f"rate limit: {limiter.limit(client_name)} requests per minute for this key")
            resp.headers["retry-after"] = str(max(1, round(wait)))
            return resp
        route = settings.routes.get(model)
        if route is None:
            REJECTED.labels("unknown_model").inc()
            return error_fn(404, f"unknown model {model!r}; known: {sorted(settings.routes)}")
        try:
            body = await request.json()
        except ValueError:
            return error_fn(400, "body is not JSON")
        # Queue for a slot, but not forever: a full CPU model answers 429 rather than piling up.
        try:
            await asyncio.wait_for(route.sem.acquire(), timeout=route.timeout_s / 2)
        except asyncio.TimeoutError:
            REJECTED.labels("model_busy").inc()
            resp = error_fn(429, f"{model} is at its concurrency limit ({route.max_concurrency})")
            resp.headers["retry-after"] = "2"
            return resp
        INFLIGHT.labels(model).inc()
        try:
            status, data = await call(route, payload_fn(body, route))
        finally:
            route.sem.release()
            INFLIGHT.labels(model).dec()
        seconds = time.perf_counter() - arrived
        usage = data.get("usage") or {} if isinstance(data, dict) else {}
        prompt, completion = int(usage.get("prompt_tokens") or 0), int(usage.get("completion_tokens") or 0)
        # Gemini's OpenAI-compatible endpoint leaves hidden thinking out of completion_tokens but
        # counts it in total_tokens, and bills it as output: count what is billed.
        completion = max(completion, int(usage.get("total_tokens") or 0) - prompt)
        emit(model, api, client_name, status, seconds, prompt, completion, route.cost(prompt, completion))
        if status != 200:
            msg = data.get("error") if isinstance(data, dict) else str(data)
            msg = msg.get("message", str(msg)) if isinstance(msg, dict) else str(msg)
            return error_fn(status if status in (400, 404, 429, 502, 503, 504) else 502, f"upstream: {msg}"[:500])
        return reply_fn(data, model)

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/health/ready")
    async def ready() -> JSONResponse:
        results: dict[str, str] = {}
        for name, route in settings.routes.items():
            if not route.health_path:
                results[name] = "not checked (hosted)"
                continue
            base = route.upstream.rstrip("/").removesuffix("/v1")
            try:
                r = await client.get(base + route.health_path, timeout=3)
                results[name] = "ok" if r.status_code == 200 else f"http {r.status_code}"
            except httpx.HTTPError as e:
                results[name] = f"down: {type(e).__name__}"
        ok = all(v == "ok" or v.startswith("not checked") for v in results.values())
        return JSONResponse({"status": "ok" if ok else "degraded", "models": results}, status_code=200 if ok else 503)

    @app.get("/metrics")
    async def metrics() -> Response:
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    @app.get("/v1/models")
    async def models(request: Request) -> JSONResponse:
        if authenticate(request) is None:
            return openai_error(401, "missing or unknown API key")
        return JSONResponse({"object": "list", "data": [{"id": n, "object": "model"} for n in settings.routes]})

    @app.post("/v1/chat/completions")
    async def chat(request: Request) -> Response:
        try:
            model = (await request.json()).get("model", "")
        except ValueError:
            return openai_error(400, "body is not JSON")

        def payload(body: dict[str, Any], route: Route) -> dict[str, Any]:
            return {**body, "model": route.upstream_model, "stream": False}

        def reply(data: dict[str, Any], m: str) -> Response:
            return JSONResponse({**data, "model": m})

        return await serve(request, model, "openai", payload, reply, openai_error)

    @app.post("/{version}/models/{model_action:path}")
    async def gemini(version: str, model_action: str, request: Request) -> Response:
        model, _, action = model_action.partition(":")
        model = model.removeprefix("models/")
        if action not in ("generateContent", "streamGenerateContent"):
            return gemini_error(404, f"unsupported action {action!r}: this gateway serves generateContent")

        def payload(body: dict[str, Any], route: Route) -> dict[str, Any]:
            return gemini_to_openai(body, route.upstream_model)

        def reply(data: dict[str, Any], m: str) -> Response:
            out = openai_to_gemini(data, m)
            if action == "streamGenerateContent":
                # One SSE event with the whole answer (as BOS's fake model does); the Brain reads it the same way.
                return StreamingResponse(iter([f"data: {json.dumps(out)}\n\n"]), media_type="text/event-stream")
            return JSONResponse(out)

        return await serve(request, model, "gemini", payload, reply, gemini_error)

    return app


if __name__ == "__main__":
    import uvicorn

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    uvicorn.run(create_app(), host=os.environ.get("HOST", "0.0.0.0"), port=int(os.environ.get("PORT", "8088")),
                log_level="warning")
