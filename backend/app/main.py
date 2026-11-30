from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from .agent import run_agent
from .config import settings
from .coverage.api import router as coverage_router
from .schemas import ChatRequest, ChatResponse

app = FastAPI(title="agent-forge backend")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(coverage_router)


@app.on_event("startup")
def _seed_on_startup() -> None:
    """Seed the (possibly ephemeral) DB on cold start if missing/empty."""
    from .coverage.seed import ensure_seeded

    ensure_seeded()


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "model": settings.model}


@app.post("/api/chat", response_model=ChatResponse)
def chat(req: ChatRequest) -> ChatResponse:
    if not req.messages:
        raise HTTPException(status_code=400, detail="messages must not be empty")
    try:
        reply = run_agent([m.model_dump() for m in req.messages])
    except Exception as exc:  # surface gateway/CLI errors to the client
        raise HTTPException(status_code=502, detail=f"agent error: {exc}") from exc
    return ChatResponse(reply=reply)
