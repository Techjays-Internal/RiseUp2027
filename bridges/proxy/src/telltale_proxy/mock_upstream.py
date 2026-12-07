"""A tiny mock model provider (OpenAI + Anthropic formats, streaming) for tests and the demo.

Not used in production. It answers deterministically, records every request it receives
(``app.state.requests``), requires an API key header (401 otherwise, like the real providers)
and can be slowed down per request with the ``x-mock-delay`` header to test timeouts.

Run standalone: ``python -m telltale_proxy.mock_upstream --port 4010``.
"""

from __future__ import annotations

import argparse
import asyncio
import json
from typing import Any

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response, StreamingResponse
from starlette.routing import Route

from telltale_proxy import formats


def _usage_numbers(body: dict[str, Any]) -> tuple[int, int]:
    text = json.dumps(body.get("messages", []), sort_keys=True) + json.dumps(body.get("system", ""))
    return max(1, len(text) // 4), 12


def _reply_text(body: dict[str, Any]) -> str:
    last = formats.last_user_text(body)
    return f"mock reply to: {last[:200]}"


def _has_key(request: Request, fmt: str) -> bool:
    if fmt == formats.ANTHROPIC:
        return bool(request.headers.get("x-api-key") or request.headers.get("authorization"))
    auth = request.headers.get("authorization", "")
    return auth.lower().startswith("bearer ") and len(auth) > len("bearer ")


def _unauthorized(fmt: str) -> JSONResponse:
    if fmt == formats.ANTHROPIC:
        body = {
            "type": "error",
            "error": {"type": "authentication_error", "message": "invalid x-api-key"},
        }
    else:
        body = {
            "error": {
                "message": "Incorrect API key provided",
                "type": "invalid_request_error",
                "code": "invalid_api_key",
            }
        }
    return JSONResponse(body, status_code=401)


def build_response(fmt: str, body: dict[str, Any], suffix: str = "") -> dict[str, Any]:
    """The full (non-streaming) response body the mock returns for ``body``."""
    in_tok, out_tok = _usage_numbers(body)
    reply = formats.ScriptedReply(
        text=_reply_text(body) + suffix,
        usage_in=in_tok,
        usage_out=out_tok,
        cache_read=int(body.get("mock_cache_read", 0) or 0),
        response_id="mock-1",
    )
    return formats.render_reply(fmt, reply, model=str(body.get("model", "mock")))


async def _handle(request: Request, fmt: str) -> Response:
    raw = await request.body()
    try:
        body = json.loads(raw or b"{}")
    except json.JSONDecodeError:
        return JSONResponse({"error": {"message": "invalid JSON"}}, status_code=400)
    request.app.state.requests.append(
        {"format": fmt, "path": request.url.path, "headers": dict(request.headers), "body": body}
    )
    if not _has_key(request, fmt):
        return _unauthorized(fmt)
    delay = float(request.headers.get("x-mock-delay", request.app.state.delay_s) or 0)
    if delay > 0:
        await asyncio.sleep(delay)
    full = build_response(fmt, body, request.app.state.reply_suffix)
    if body.get("stream"):
        chunks = formats.synthesize_stream(fmt, full)

        async def gen():
            for chunk in chunks:
                yield formats.sse_encode(chunk).encode()

        return StreamingResponse(gen(), media_type="text/event-stream")
    return JSONResponse(full)


async def _openai(request: Request) -> Response:
    return await _handle(request, formats.OPENAI)


async def _anthropic(request: Request) -> Response:
    return await _handle(request, formats.ANTHROPIC)


async def _health(_: Request) -> Response:
    return JSONResponse({"status": "ok"})


def create_app(delay_s: float = 0.0) -> Starlette:
    """Build the mock app. ``app.state.requests`` lists every request received."""
    app = Starlette(
        routes=[
            Route("/v1/chat/completions", _openai, methods=["POST"]),
            Route("/chat/completions", _openai, methods=["POST"]),
            Route("/v1/messages", _anthropic, methods=["POST"]),
            Route("/health", _health, methods=["GET"]),
        ]
    )
    app.state.requests = []
    app.state.delay_s = delay_s
    app.state.reply_suffix = ""  # appended to every reply (tests)
    return app


def main(argv: list[str] | None = None) -> None:
    import uvicorn

    parser = argparse.ArgumentParser(description="Telltale mock model provider (tests/demo)")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--delay", type=float, default=0.0)
    args = parser.parse_args(argv)
    uvicorn.run(create_app(args.delay), host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
