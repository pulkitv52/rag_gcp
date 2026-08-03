from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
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
    content: str = Field(min_length=1, max_length=8000)
    created_at: datetime = Field(default_factory=utcnow)
    image_base64: str | None = None


class ChatRequest(BaseModel):
    conversation_id: UUID | None = None
    message: str = Field(min_length=1, max_length=8000)
    image_base64: str | None = None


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

