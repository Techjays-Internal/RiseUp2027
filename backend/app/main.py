"""FastAPI entry point.

Run from backend/:  uv run uvicorn app.main:app --reload --port 8000
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.core.exceptions import AppError
from app.core.logging import setup_logging
from app.agents.common import checkpointer
from app.db import mongo
from app.routes import api_router
from app.services import cleaning_service, job_service, marketplace_service

setup_logging()
log = logging.getLogger("app")


@asynccontextmanager
async def lifespan(_: FastAPI):
    # If Mongo is down, the API still starts: /api/health reports it and
    # data routes retry the connection (503 until it is back).
    await job_service.start_worker()
    await cleaning_service.start_worker()
    if await mongo.init_db():
        await job_service.recover_interrupted()
        await cleaning_service.resume_interrupted()
        await marketplace_service.recover_interrupted()
    yield
    await job_service.stop_worker()
    await cleaning_service.stop_worker()
    checkpointer.close()
    await mongo.close_db()


app = FastAPI(
    title=f"{settings.app_name} API",
    version="0.2.0",
    description=(
        "Demand planning for any small business: upload sales history, get tomorrow's plan from a background "
        "agent (TimesFM forecasts), chat with your data, with persistent agent memory in MongoDB."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,  # session cookie
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(AppError)
async def app_error_handler(_: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": str(exc)})


app.include_router(api_router)
