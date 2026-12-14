"""FastAPI decision service (``core/api/decide.yaml``): ``POST /v1/decide``,
``POST /v1/decide/batch``, ``GET /v1/health``.

    uv run python -m telltale_models serve [--config telltale.config.yaml] [--set k=v]
"""

from __future__ import annotations

from typing import Any

from fastapi import Body, FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from telltale_core.config import Settings, load_config
from telltale_models.engine import DecisionEngine, Item
from telltale_models.questions import QUESTION_NAMES
from telltale_models.schema import DecideRequest

MAX_BATCH = 256
VALID = "valid questions: " + ", ".join(QUESTION_NAMES)


class BadRequest(Exception):
    def __init__(self, error: str, detail: str) -> None:
        super().__init__(detail)
        self.error, self.detail = error, detail


def parse_item(body: Any, where: str = "") -> Item:
    if not isinstance(body, dict):
        raise BadRequest("invalid_request", f"{where}body must be a JSON object")
    try:
        req = DecideRequest.model_validate(body)
    except ValidationError as exc:
        first = exc.errors()[0]
        loc = ".".join(str(p) for p in first["loc"])
        raise BadRequest("invalid_request", f"{where}{loc}: {first['msg']}") from None
    if req.question not in QUESTION_NAMES:
        raise BadRequest("unknown_question", f"{where}{req.question!r}; {VALID}")
    if not req.context.strip():
        raise BadRequest("empty_context", f"{where}context must not be empty")
    return req.question, req.context, req.extra_dict()


def create_app(settings: Settings | None = None, engine: DecisionEngine | None = None) -> FastAPI:
    settings = settings or load_config()
    engine = engine or DecisionEngine(settings.models.decision)
    app = FastAPI(title="Telltale decision model service", version="0.1.0")
    app.state.engine = engine

    @app.exception_handler(BadRequest)
    async def _bad(_req: Any, exc: BadRequest) -> JSONResponse:
        return JSONResponse({"error": exc.error, "detail": exc.detail}, status_code=400)

    @app.exception_handler(RequestValidationError)
    async def _invalid(_req: Any, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            {"error": "invalid_request", "detail": str(exc.errors()[0].get("msg", "invalid"))},
            status_code=400,
        )

    @app.post("/v1/decide")
    def decide(body: Any = Body(...)) -> dict[str, Any]:  # noqa: B008
        q, ctx, extra = parse_item(body)
        return engine.decide(q, ctx, extra).to_json()

    @app.post("/v1/decide/batch")
    def decide_batch(body: Any = Body(...)) -> dict[str, Any]:  # noqa: B008
        items = body.get("items") if isinstance(body, dict) else None
        if not isinstance(items, list) or not items:
            raise BadRequest("invalid_request", "items must be a non-empty list")
        if len(items) > MAX_BATCH:
            raise BadRequest("invalid_request", f"at most {MAX_BATCH} items per batch")
        parsed = [parse_item(it, f"items[{i}]: ") for i, it in enumerate(items)]
        return {"results": [d.to_json() for d in engine.decide_many(parsed)]}

    @app.get("/v1/health")
    def health() -> dict[str, Any]:
        return engine.health()

    return app
