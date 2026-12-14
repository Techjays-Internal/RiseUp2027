"""TimesFM forecasting API.

    POST /forecast   {"horizon": 1, "series": {"Milk": [...], "Tea": [...]}}
    GET  /health     200 when the model is ready, 503 while loading or on error
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Response, status

from app.config import settings
from app.model import manager
from app.schemas import ForecastRequest, ForecastResponse, Health

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):
    load_task = asyncio.create_task(asyncio.to_thread(manager.load))
    yield
    load_task.cancel()


app = FastAPI(
    title="TimesFM Service",
    version="0.1.0",
    description="Google TimesFM 2.5 (200M) zero-shot forecasting over HTTP, CPU-only.",
    lifespan=lifespan,
)


@app.get("/health", response_model=Health)
def health(response: Response) -> Health:
    if manager.status != "ready":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return Health(status=manager.status, model=settings.checkpoint, error=manager.error)


@app.post("/forecast", response_model=ForecastResponse)
async def forecast(req: ForecastRequest) -> ForecastResponse:
    if manager.status != "ready":
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, f"Model is {manager.status}. {manager.error or ''}".strip())
    # CPU-bound: run off the event loop so /health stays responsive.
    forecasts = await asyncio.to_thread(manager.forecast, req.series, req.horizon)
    return ForecastResponse(model="TimesFM 2.5 (200M)", horizon=req.horizon, forecasts=forecasts)
