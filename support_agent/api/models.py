"""Request and response models for the HTTP API (also the source of the UI's TypeScript types)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class Health(BaseModel):
    ok: bool
    llm_message: str
    model: str
    store_today: str
    agent_mode: str  # case | skills


class SessionCreated(BaseModel):
    session_id: str
    run_id: str  # traces/<run_id>.jsonl


class ChatRequest(BaseModel):
    session_id: str | None = Field(default=None, description="Omit to start a new conversation")
    message: str = Field(min_length=1, max_length=2000)


class Stage(BaseModel):
    code: str  # NEW | VERIFIED | RESOLVED
    label: str
    action: str | None = None
    order_id: str | None = None
    skill: str | None = None  # which skill resolved it


class TurnStats(BaseModel):
    model_calls: int
    tool_calls: int
    total_tokens: int
    est_cost_usd: float
    wall_ms: int


class ChatResponse(BaseModel):
    session_id: str
    run_id: str
    reply: str
    stage: Stage
    turn: TurnStats


class ApprovalItem(BaseModel):
    id: int
    order_id: str | None
    customer_id: str | None
    customer_name: str | None
    skill: str
    action: str
    status: str  # pending_approval | approved | rejected
    amount: int
    reason: str
    note: str | None
    created_at: str
    decided_at: str | None
    decided_by: str | None
    decision_note: str | None


class ApprovalDecision(BaseModel):
    decision: Literal["approve", "reject"]
    reviewer: str = Field(default="staff", min_length=1, max_length=80)
    note: str = Field(default="", max_length=500)


class TraceResponse(BaseModel):
    run_id: str
    events: list[dict]
