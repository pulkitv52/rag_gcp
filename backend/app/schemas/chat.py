from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


def utcnow() -> datetime:
    return datetime.now(tz=UTC)


class MessageRole(StrEnum):
    system = "system"
    user = "user"
    assistant = "assistant"


class ChatMessage(BaseModel):
    role: MessageRole
    content: str = Field(min_length=1, max_length=50000)
    created_at: datetime = Field(default_factory=utcnow)
    image_base64: str | None = None
    file_base64: str | None = None
    file_name: str | None = None
    dashboard_artifact: dict[str, Any] | None = None
    citations: list[dict[str, Any]] = Field(default_factory=list)


class ChatRequest(BaseModel):
    conversation_id: UUID | None = None
    message: str = Field(min_length=1, max_length=8000)
    image_base64: str | None = None
    file_base64: str | None = None
    file_name: str | None = None
    agent_team_enabled: bool | None = False
    web_search_enabled: bool | None = False
    document_rag_enabled: bool | None = False


class ChatResponse(BaseModel):
    conversation_id: UUID
    assistant_message: ChatMessage
    messages: list[ChatMessage]


class ConversationSummary(BaseModel):
    id: UUID
    title: str
    message_count: int
    updated_at: datetime


class ConversationDetail(ConversationSummary):
    messages: list[ChatMessage]



