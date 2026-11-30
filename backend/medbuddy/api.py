"""FastAPI backend. Week 1 exposes /chat and /health; the React app arrives in Week 2.

    uvicorn medbuddy.api:app --reload      # then open http://localhost:8000/docs
"""
from fastapi import FastAPI
from pydantic import BaseModel

from . import config
from .graph import run_agent
from .tools import _load

app = FastAPI(title="Medicine Buddy", version="0.1.0")


class ChatRequest(BaseModel):
    message: str
    thread_id: str | None = None


@app.post("/chat")
def chat(request: ChatRequest):
    result = run_agent(request.message, thread_id=request.thread_id)
    return {k: v for k, v in result.items() if k != "trace"}


@app.get("/health")
def health():
    data = {name: len(_load(f"{name}.json")[key]) for name, key in
            [("medicines", "medicines"), ("jan_aushadhi", "generics"), ("interactions", "interactions")]}
    return {
        "status": "ok",
        "model": config.MODEL_NAME,
        "env_configured": all([config.OPENAI_BASE_URL, config.OPENAI_API_KEY, config.MODEL_NAME]),
        "data_records": data,
    }
