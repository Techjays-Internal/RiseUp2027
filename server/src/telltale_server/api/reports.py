"""``GET /api/reports/{session,scan}/{id}?format=md|pdf`` (M09-T05)."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Request, Response

from telltale_server.api.errors import not_found
from telltale_server.api.read import runtime
from telltale_server.reports.render import markdown_to_pdf, scan_report, session_report

router = APIRouter(prefix="/api/reports")


def _respond(text: str, fmt: str, name: str) -> Response:
    if fmt == "pdf":
        return Response(
            markdown_to_pdf(text, title=name),
            media_type="application/pdf",
            headers={"Content-Disposition": f'inline; filename="{name}.pdf"'},
        )
    return Response(text, media_type="text/markdown; charset=utf-8")


@router.get("/session/{id}")
def session(request: Request, id: str, format: Literal["md", "pdf"] = "md") -> Response:
    text = session_report(runtime(request).storage, id)
    if text is None:
        raise not_found("session", id)
    return _respond(text, format, f"session-{id}")


@router.get("/scan/{id}")
def scan(request: Request, id: str, format: Literal["md", "pdf"] = "md") -> Response:
    text = scan_report(runtime(request).storage, id)
    if text is None:
        raise not_found("scan", id)
    return _respond(text, format, f"scan-{id}")
