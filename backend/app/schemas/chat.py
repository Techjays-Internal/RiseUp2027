from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.procurement import PurchaseList

MAX_ATTACHED_FILES = 5


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str
    at: datetime
    tools_used: list[str] = Field(default_factory=list, description="Tools the assistant ran for this answer")
    code: list[str] = Field(default_factory=list, description="Python the assistant ran in the sandbox for this answer")
    images: list[str] = Field(default_factory=list, description="Chart image ids (GET /api/chats/images/{id})")
    procurement_runs: list[str] = Field(default_factory=list, description="Procurement runs started in this reply")


class SendMessage(BaseModel):
    content: str = Field(min_length=1, max_length=2000)


# ---- chat sessions --------------------------------------------------------------


class AttachedFile(BaseModel):
    id: str
    filename: str
    start_date: str
    end_date: str
    item_count: int


class ChatSessionSummary(BaseModel):
    id: str
    title: str
    dataset_ids: list[str]
    purchase_list_ids: list[str] = []
    created_at: datetime
    updated_at: datetime
    message_count: int


class ChatSessionDetail(BaseModel):
    id: str
    title: str
    files: list[AttachedFile]
    purchase_lists: list[PurchaseList] = []
    messages: list[ChatMessage]
    suggestions: list[str] = []
    created_at: datetime
    updated_at: datetime


class CreateSession(BaseModel):
    dataset_ids: list[str] = Field(default_factory=list, max_length=MAX_ATTACHED_FILES)
    purchase_list_ids: list[str] = Field(default_factory=list, max_length=MAX_ATTACHED_FILES)


class UpdateSession(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=80)
    dataset_ids: list[str] | None = Field(None, max_length=MAX_ATTACHED_FILES, description="Replace attached files")
    purchase_list_ids: list[str] | None = Field(None, max_length=MAX_ATTACHED_FILES, description="Replace attached purchase lists")


class DataChatReply(BaseModel):
    session_id: str
    title: str
    reply: ChatMessage
