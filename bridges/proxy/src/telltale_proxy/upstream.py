"""The Telltale cassette upstream: the provider LiteLLM talks to (DECISIONS.md M02-Q2).

LiteLLM stays unmodified and routes every model to this small server, which speaks the
OpenAI chat-completions and Anthropic messages formats (incl. streaming) and acts per mode:

- ``live``    forward to the real provider, record nothing
- ``record``  forward to the real provider and store request key + response in the cassette
- ``replay``  answer from the cassette, never call out; unknown request → 404 with the key
              (strict) or the nearest entry by messages prefix (lenient)
- ``script``  answer the Nth request with the Nth scripted response (D-08) and write the
              cassette, which then replays like any recording

Because every mode goes through LiteLLM the same way, every mode emits the same L0 span.
Errors are always provider-shaped JSON, so the agent's SDK raises its normal API error.
"""

from __future__ import annotations

import asyncio
import contextlib
import hmac
import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
import structlog
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response, StreamingResponse
from starlette.routing import Route

from telltale_proxy import formats
from telltale_proxy.cassette import (
    Cassette,
    CassetteError,
    Entry,
    prepare_request,
    redact_response,
)
from telltale_proxy.script import ScriptError, ScriptFile, load_script, render_step

log = structlog.get_logger(__name__)

MODES = ("live", "record", "replay", "script")
PROVIDER_KEY_ENV = {formats.ANTHROPIC: "ANTHROPIC_API_KEY", formats.OPENAI: "OPENAI_API_KEY"}
_FORWARD_HEADERS = ("anthropic-version", "anthropic-beta", "openai-organization", "openai-project")


@dataclass(slots=True)
class UpstreamConfig:
    mode: str = "replay"
    cassette: Path | None = None
    script: Path | None = None
    strict: bool = True
    overwrite: bool = False
    timeout_s: float = 60.0
    allowlist: frozenset[str] = frozenset()
    provider_bases: dict[str, str] = field(
        default_factory=lambda: {
            formats.ANTHROPIC: "https://api.anthropic.com",
            formats.OPENAI: "https://api.openai.com/v1",
        }
    )
    provider_keys: dict[str, str | None] = field(default_factory=dict)
    transport: httpx.AsyncBaseTransport | None = None  # tests: in-process provider
    cassette_dir: Path = field(default_factory=lambda: Path("fixtures/scenarios"))
    admin_key: str | None = None  # protects /_telltale/* (the proxy master key)
    internal_key: str | None = None  # required on model routes when set (LiteLLM's key)

    def key_for(self, fmt: str) -> str | None:
        if fmt in self.provider_keys:
            return self.provider_keys[fmt]
        return os.environ.get(PROVIDER_KEY_ENV[fmt]) or None


class LoadError(ValueError):
    """A runtime load request is invalid (bad mode, missing file, path outside cassette_dir)."""


def _inside(path: Path, root: Path) -> bool:
    return path.resolve().is_relative_to(root.resolve())


def resolve_under(value: str | os.PathLike[str], root: Path) -> Path:
    """Resolve a load path: relative to the cwd if that lands inside ``root``, else relative
    to ``root``; absolute paths must already be inside ``root``."""
    raw = Path(value).expanduser()
    candidates = [raw] if raw.is_absolute() else [Path.cwd() / raw, root / raw]
    for candidate in candidates:
        if _inside(candidate, root):
            return candidate.resolve()
    raise LoadError(f"path {str(value)!r} is outside proxy.cassette_dir ({root})")


class UpstreamState:
    """Mutable per-process state: mode, cassette, script position, HTTP client.

    In record/replay/script mode the upstream may start with nothing loaded (e.g. ``make up``
    before a scenario is chosen); model requests then get a clean error until a cassette is
    loaded with ``POST /_telltale/load``. ``load`` swaps everything under the lock at once.
    """

    def __init__(self, cfg: UpstreamConfig) -> None:
        if cfg.mode not in MODES:
            raise ValueError(f"proxy mode must be one of {', '.join(MODES)}, got {cfg.mode!r}")
        self.cfg = cfg
        self.lock = asyncio.Lock()
        self.mode = cfg.mode
        self.cassette: Cassette | None = None
        self.script: ScriptFile | None = None
        self.script_path: Path | None = None
        self.count = 0
        self.client: httpx.AsyncClient | None = None
        if cfg.mode == "script" and cfg.script is not None and cfg.cassette is None:
            cfg.cassette = cfg.script.with_name("cassette.jsonl")
        if cfg.mode != "live" and cfg.cassette is not None:
            self._apply(*self._prepare(cfg.mode, cfg.cassette, cfg.script))

    @property
    def loaded(self) -> bool:
        return self.mode == "live" or self.cassette is not None

    @staticmethod
    def _prepare(
        mode: str, cassette: Path | None, script: Path | None
    ) -> tuple[str, Cassette | None, ScriptFile | None, Path | None]:
        """Build (without touching live state) what a mode needs. Raises on bad files."""
        if mode not in MODES:
            raise LoadError(f"mode must be one of {', '.join(MODES)}, got {mode!r}")
        if mode == "live":
            return mode, None, None, None
        if mode == "script" and script is None:
            raise LoadError("mode 'script' needs a scripted responses file ('script')")
        if mode == "script" and cassette is None:
            cassette = script.with_name("cassette.jsonl")  # type: ignore[union-attr]
        if cassette is None:
            raise LoadError(f"mode {mode!r} needs a cassette path ('cassette')")
        if mode == "replay":
            return mode, Cassette.load(cassette), None, None
        if mode == "record":
            c = (
                Cassette.load(cassette, allow_incomplete=True)
                if cassette.is_file()
                else Cassette(cassette)
            )
            c.mode = "record"
            return mode, c, None, None
        return mode, Cassette(cassette), load_script(script), script  # type: ignore[arg-type]

    def _apply(
        self, mode: str, cassette: Cassette | None, script: ScriptFile | None, path: Path | None
    ) -> None:
        self.mode, self.cassette, self.script, self.script_path = mode, cassette, script, path
        self.count = 0
        if mode == "script":
            self.start_script_run()

    async def load(self, mode: str, cassette: Path | None, script: Path | None) -> None:
        prepared = self._prepare(mode, cassette, script)  # may raise; live state untouched
        async with self.lock:
            self._apply(*prepared)

    def start_script_run(self) -> None:
        assert self.script is not None and self.cassette is not None
        self.count = 0
        self.cassette = Cassette(self.cassette.path, scenario=self.script.scenario)
        self.cassette.mode = "script"
        self.cassette.mark(complete=False, reason="script run in progress")

    def describe(self) -> dict[str, Any]:
        c = self.cassette
        return {
            "mode": self.mode,
            "loaded": self.loaded,
            "cassette": str(c.path) if c else None,
            "script": str(self.script_path) if self.script_path else None,
            "entries": len(c) if c else 0,
            "complete": c.complete if c else None,
            "incomplete_reason": c.incomplete_reason if c else None,
            "requests": self.count,
            "scripted": len(self.script.responses) if self.script else None,
            "cassette_dir": str(self.cfg.cassette_dir),
        }

    def http(self) -> httpx.AsyncClient:
        if self.client is None:
            self.client = httpx.AsyncClient(
                timeout=httpx.Timeout(self.cfg.timeout_s), transport=self.cfg.transport
            )
        return self.client


def _error(fmt: str, status: int, message: str, **headers: str) -> JSONResponse:
    body = formats.error_body(fmt, status, message)
    return JSONResponse(body, status_code=status, headers=headers)


def _timeout(fmt: str, cfg: UpstreamConfig) -> JSONResponse:
    return _error(fmt, 504, f"telltale proxy: upstream {fmt} timed out after {cfg.timeout_s}s")


def _serve(entry: Entry, *, replay: bool) -> Response:
    headers = {"x-telltale-replay": "true"} if replay else {}
    status = int(entry.response.get("status", 200))
    if "stream" in entry.response:
        events = list(entry.response["stream"])

        async def gen():
            for event in events:
                yield formats.sse_encode(event).encode()

        return StreamingResponse(
            gen(), status_code=status, media_type="text/event-stream", headers=headers
        )
    return JSONResponse(entry.response.get("body"), status_code=status, headers=headers)


def _record(state: UpstreamState, fmt: str, body: dict[str, Any], response: dict[str, Any]) -> None:
    """Store one exchange (record mode). Never raises into the request path."""
    try:
        assert state.cassette is not None
        allow = state.cfg.allowlist
        key, request, found = prepare_request(fmt, body, allow)
        redacted, found_resp = redact_response(response, allow)
        policy = "overwrite" if state.cfg.overwrite else "keep_first"
        entry = Entry(key, 0, fmt, request, redacted, found + found_resp)
        added = state.cassette.add(entry, policy)
        log.info("proxy.recorded", key=key[:12], kept_existing=not added)
    except Exception as exc:  # recording must not break the caller's answer
        log.error("proxy.record_failed", error=f"{type(exc).__name__}: {exc}")


def _upstream_url(cfg: UpstreamConfig, fmt: str) -> str:
    base = cfg.provider_bases[fmt].rstrip("/")
    return f"{base}/v1/messages" if fmt == formats.ANTHROPIC else f"{base}/chat/completions"


def _forward_headers(request: Request, fmt: str, key: str) -> dict[str, str]:
    headers = {"content-type": "application/json"}
    for name in _FORWARD_HEADERS:
        if name in request.headers:
            headers[name] = request.headers[name]
    if fmt == formats.ANTHROPIC:
        headers["x-api-key"] = key
        headers.setdefault("anthropic-version", "2023-06-01")
    else:
        headers["authorization"] = f"Bearer {key}"
    return headers


async def _forward(
    state: UpstreamState, request: Request, fmt: str, body: dict[str, Any], *, record: bool
) -> Response:
    cfg = state.cfg
    key = cfg.key_for(fmt)
    if not key:
        env = PROVIDER_KEY_ENV[fmt]
        return _error(
            fmt,
            401,
            f"telltale proxy: no upstream API key for {fmt}; set {env} in .env "
            f"(needed only in live/record mode; replay and script need none)",
        )
    url = _upstream_url(cfg, fmt)
    client = state.http()
    req = client.build_request(
        "POST", url, headers=_forward_headers(request, fmt, key), content=json.dumps(body)
    )
    try:
        resp = await asyncio.wait_for(client.send(req, stream=True), timeout=cfg.timeout_s)
    except (TimeoutError, httpx.TimeoutException):
        return _timeout(fmt, cfg)
    except httpx.HTTPError as exc:
        msg = f"telltale proxy: upstream {fmt} unreachable ({type(exc).__name__})"
        return _error(fmt, 502, msg)

    streaming = resp.headers.get("content-type", "").startswith("text/event-stream")
    if not streaming or resp.status_code >= 400:
        try:
            raw = await asyncio.wait_for(resp.aread(), timeout=cfg.timeout_s)
        except (TimeoutError, httpx.HTTPError):
            await resp.aclose()
            return _timeout(fmt, cfg)
        await resp.aclose()
        try:
            payload = json.loads(raw or b"null")
        except json.JSONDecodeError:
            return Response(raw, status_code=resp.status_code, media_type="text/plain")
        if record and resp.status_code < 400:
            _record(state, fmt, body, {"status": resp.status_code, "body": payload})
        return JSONResponse(payload, status_code=resp.status_code)

    parser = formats.SSEParser()
    events: list[dict[str, Any]] = []

    async def relay():
        completed = False
        try:
            async for chunk in resp.aiter_raw():
                events.extend(parser.feed(chunk))
                yield chunk
            events.extend(parser.flush())
            completed = True
        except httpx.HTTPError as exc:
            log.warning("proxy.stream_interrupted", error=type(exc).__name__)
        finally:
            await resp.aclose()
            if record and completed:
                _record(state, fmt, body, {"status": resp.status_code, "stream": events})

    return StreamingResponse(relay(), status_code=resp.status_code, media_type="text/event-stream")


async def _replay(state: UpstreamState, fmt: str, body: dict[str, Any]) -> Response:
    cassette = state.cassette  # one reference: a concurrent load can't split this request
    assert cassette is not None
    key, normalised, _ = prepare_request(fmt, body, state.cfg.allowlist)
    entry = cassette.lookup(key)
    if entry is None and not state.cfg.strict:
        entry = cassette.nearest(fmt, normalised)
        if entry is not None:
            log.info("proxy.replay_nearest", key=key[:12], matched=entry.key[:12])
    if entry is None:
        log.info("proxy.replay_miss", key=key[:12])
        return _error(
            fmt,
            404,
            f"telltale replay: no cassette entry for request key {key} "
            f"(cassette {cassette.path.name}, strict={state.cfg.strict})",
            **{"x-telltale-key": key},
        )
    return _serve(entry, replay=True)


async def _scripted(state: UpstreamState, fmt: str, body: dict[str, Any]) -> Response:
    assert state.script is not None and state.cassette is not None
    script = state.script
    total = len(script.responses)
    async with state.lock:
        index = state.count
        state.count += 1
        if index >= total:
            reason = f"request {index + 1} exceeded the {total} scripted responses"
            state.cassette.mark(complete=False, reason=reason)
            log.warning("proxy.script_exhausted", scenario=script.scenario, request=index + 1)
            return _error(
                fmt,
                400,
                f"telltale script: scenario {script.scenario!r} has {total} scripted "
                f"responses but received request {index + 1}; cassette saved as incomplete",
            )
        status, full = render_step(
            script.responses[index], fmt=fmt, request=body, index=index, scenario=script.scenario
        )
        streamed = bool(body.get("stream")) and status < 400
        response: dict[str, Any] = {"status": status}
        if streamed:
            response["stream"] = formats.synthesize_stream(fmt, full)
        else:
            response["body"] = full
        allow = state.cfg.allowlist
        key, request, found = prepare_request(fmt, body, allow)
        redacted, found_resp = redact_response(response, allow)
        entry = Entry(key, 0, fmt, request, redacted, found + found_resp)
        state.cassette.add(entry, "append")
        if index + 1 == total:
            state.cassette.mark(complete=True)
    return _serve(entry, replay=True)


def _presented_key(request: Request) -> str:
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return request.headers.get("x-api-key", "")


def _key_ok(request: Request, expected: str | None) -> bool:
    if not expected:
        return True
    return hmac.compare_digest(_presented_key(request).encode(), expected.encode())


LOAD_HINT = (
    "load one with POST /_telltale/load "
    '{"mode": "replay", "cassette": "<target>/cassette.jsonl"} (paths under proxy.cassette_dir, '
    "master key as bearer token) or set TELLTALE_CASSETTE / TELLTALE_PROXY_SCRIPT"
)


def create_app(cfg: UpstreamConfig) -> Starlette:
    """Build the cassette upstream. Raises ``CassetteError``/``ScriptError`` on bad files
    configured at start-up; with no cassette configured it starts unloaded."""
    state = UpstreamState(cfg)

    async def handle(request: Request) -> Response:
        fmt = formats.format_for_path(request.url.path) or formats.OPENAI
        if not _key_ok(request, cfg.internal_key):
            return _error(fmt, 401, "telltale proxy: model routes are for the LiteLLM proxy only")
        try:
            body = json.loads(await request.body() or b"{}")
            if not isinstance(body, dict):
                raise ValueError("request body must be a JSON object")
        except (json.JSONDecodeError, ValueError) as exc:
            return _error(fmt, 400, f"telltale proxy: invalid request body ({exc})")
        mode = state.mode
        if not state.loaded:
            return _error(
                fmt, 400, f"telltale proxy: no cassette loaded (mode={mode}); {LOAD_HINT}"
            )
        try:
            if mode == "replay":
                return await _replay(state, fmt, body)
            if mode == "script":
                return await _scripted(state, fmt, body)
            return await _forward(state, request, fmt, body, record=mode == "record")
        except CassetteError as exc:
            return _error(fmt, 500, f"telltale proxy: {exc}")
        except Exception as exc:  # never hang the caller: always a clean error
            log.error("proxy.upstream_error", error=f"{type(exc).__name__}: {exc}")
            return _error(fmt, 500, f"telltale proxy: internal error ({type(exc).__name__})")

    def admin(fn):  # noqa: ANN001, ANN202
        async def wrapped(request: Request) -> Response:
            if not _key_ok(request, cfg.admin_key):
                return JSONResponse(
                    {"error": "admin endpoints need the proxy master key (bearer or x-api-key)"},
                    status_code=401,
                )
            return await fn(request)

        return wrapped

    async def health(_: Request) -> Response:
        return JSONResponse(
            {
                "status": "ok",
                "mode": state.mode,
                "loaded": state.loaded,
                "entries": len(state.cassette) if state.cassette is not None else 0,
            }
        )

    async def status(_: Request) -> Response:
        return JSONResponse(state.describe())

    async def load(request: Request) -> Response:
        """Swap the active mode/cassette/script atomically (paths under proxy.cassette_dir)."""
        try:
            data = json.loads(await request.body() or b"{}")
            if not isinstance(data, dict):
                raise LoadError("body must be a JSON object")
            mode = str(data.get("mode") or state.mode)
            if mode == "live":
                raise LoadError("mode must be replay, script or record")
            root = Path(cfg.cassette_dir)
            cassette = resolve_under(data["cassette"], root) if data.get("cassette") else None
            script = resolve_under(data["script"], root) if data.get("script") else None
            await state.load(mode, cassette, script)
        except json.JSONDecodeError as exc:
            return JSONResponse({"error": f"invalid JSON ({exc.msg})"}, status_code=400)
        except (LoadError, CassetteError, ScriptError) as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        log.info("proxy.loaded", mode=state.mode, cassette=str(cassette) if cassette else None)
        return JSONResponse({"status": "loaded", **state.describe()})

    async def reset(_: Request) -> Response:
        """Start a new run: script position back to 1 (fresh cassette), replay counters reset."""
        async with state.lock:
            if state.mode == "script" and state.script is not None:
                state.start_script_run()
            elif state.cassette is not None:
                state.cassette.reset_counters()
        return JSONResponse({"status": "reset", "mode": state.mode})

    @contextlib.asynccontextmanager
    async def lifespan(_: Starlette):
        yield
        if state.client is not None:
            await state.client.aclose()

    app = Starlette(
        routes=[
            Route("/v1/chat/completions", handle, methods=["POST"]),
            Route("/chat/completions", handle, methods=["POST"]),
            Route("/v1/messages", handle, methods=["POST"]),
            Route("/health", health, methods=["GET"]),
            Route("/_telltale/status", admin(status), methods=["GET"]),
            Route("/_telltale/state", admin(status), methods=["GET"]),
            Route("/_telltale/load", admin(load), methods=["POST"]),
            Route("/_telltale/reset", admin(reset), methods=["POST"]),
        ],
        lifespan=lifespan,
    )
    app.state.telltale = state
    return app
