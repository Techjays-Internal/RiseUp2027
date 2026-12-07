"""All ``/api`` routes in one router (mounted by ``telltale_server.app``)."""

from __future__ import annotations

from fastapi import APIRouter

from telltale_server.api import read, reports, scans, stream, write


def create_api_router() -> APIRouter:
    router = APIRouter()
    for module in (read, write, scans, stream, reports):
        router.include_router(module.router)
    return router
