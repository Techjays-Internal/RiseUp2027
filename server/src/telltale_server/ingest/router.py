"""HTTP routes for ingest. M09 mounts them: ``app.include_router(create_ingest_router(svc))``.

- ``POST /ingest/otlp``: OTLP/HTTP traces, JSON or protobuf (gzip/deflate accepted).
  200 on success; 400 with a reason for malformed input (nothing written); 415 for an
  unsupported content type.
- ``POST /ingest/hook``: one Claude Code hook payload (or a list). 202 on success, also for
  unknown hook events (stored as extra); 400 if a payload is missing ``session_id``.
"""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse

from telltale_server.ingest.otlp import PROTOBUF_TYPES, IngestError, UnsupportedMediaType
from telltale_server.ingest.service import IngestService


def create_ingest_router(service: IngestService) -> APIRouter:
    router = APIRouter(prefix="/ingest", tags=["ingest"])

    @router.post("/otlp")
    async def ingest_otlp(request: Request) -> Response:
        body = await request.body()
        ctype = request.headers.get("content-type")
        try:
            result = await service.ingest_otlp(body, ctype, request.headers.get("content-encoding"))
        except UnsupportedMediaType as exc:
            return JSONResponse({"detail": str(exc)}, status_code=415)
        except IngestError as exc:
            return JSONResponse({"detail": str(exc)}, status_code=400)
        if (ctype or "").split(";")[0].strip().lower() in PROTOBUF_TYPES:
            from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import (
                ExportTraceServiceResponse,
            )

            return Response(
                ExportTraceServiceResponse().SerializeToString(),
                media_type="application/x-protobuf",
            )
        return JSONResponse({"partialSuccess": {}, **result.as_dict()})

    @router.post("/hook", status_code=202)
    async def ingest_hook(request: Request) -> Response:
        try:
            payload: Any = json.loads(await request.body() or b"null")
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            return JSONResponse({"detail": f"body is not valid JSON: {exc}"}, status_code=400)
        payloads = payload if isinstance(payload, list) else [payload]
        try:
            result = await service.ingest_hooks(payloads)
        except IngestError as exc:
            return JSONResponse({"detail": str(exc)}, status_code=400)
        return JSONResponse(result.as_dict(), status_code=202)

    return router
