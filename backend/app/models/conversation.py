from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, UTC
from uuid import UUID, uuid4
from app.schemas.chat import ChatMessage


@dataclass
class Conversation:
    id: UUID = field(default_factory=uuid4)
    user_id: str = ""
    title: str = "New conversation"
    messages: list[ChatMessage] = field(default_factory=list)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))


