from __future__ import annotations

import asyncio
from uuid import UUID, uuid4

from app.models.conversation import Conversation
from app.schemas.chat import ChatMessage, MessageRole


class ConversationNotFoundError(KeyError):
    pass


class InMemoryConversationStore:
    def __init__(self) -> None:
        self._conversations: dict[UUID, Conversation] = {}
        self._lock = asyncio.Lock()

    async def create(self, title: str = "New conversation") -> Conversation:
        async with self._lock:
            conversation = Conversation(id=uuid4(), title=title)
            self._conversations[conversation.id] = conversation
            return conversation

    async def list(self) -> list[Conversation]:
        async with self._lock:
            return sorted(self._conversations.values(), key=lambda item: item.updated_at, reverse=True)

    async def get(self, conversation_id: UUID) -> Conversation:
        async with self._lock:
            try:
                return self._conversations[conversation_id]
            except KeyError as exc:
                raise ConversationNotFoundError(conversation_id) from exc

    async def append_message(self, conversation_id: UUID, message: ChatMessage) -> Conversation:
        async with self._lock:
            conversation = self._conversations.get(conversation_id)
            if conversation is None:
                raise ConversationNotFoundError(conversation_id)

            conversation.messages.append(message)
            conversation.touch()
            if message.role == MessageRole.user and conversation.title == "New conversation":
                conversation.title = self._build_title(message.content)
            return conversation

    async def ensure(self, conversation_id: UUID | None) -> Conversation:
        if conversation_id is None:
            return await self.create()
        try:
            return await self.get(conversation_id)
        except ConversationNotFoundError:
            return await self.create()

    @staticmethod
    def _build_title(message: str) -> str:
        compact = " ".join(message.split())
        if len(compact) <= 48:
            return compact
        return f"{compact[:45].rstrip()}..."



