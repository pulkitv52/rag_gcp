from __future__ import annotations

from collections.abc import AsyncIterator

from fastapi.testclient import TestClient

from app.api.routes.chat import get_chat_assistant
from app.core.database import get_document_store
from app.main import app


class FakeAssistant:
    async def generate_reply(self, conversation, user_message: str, user_memories: list | None = None, web_search_enabled: bool = False) -> str:
        return f"model reply: {user_message}"

    async def stream_reply(self, conversation, user_message: str, user_memories: list | None = None, web_search_enabled: bool = False) -> AsyncIterator[str]:
        for chunk in ("model ", "reply: ", user_message):
            yield chunk


class FakeStore:
    def __init__(self) -> None: self.conversations: dict[str, dict] = {}
    async def create_or_get_conversation(self, conversation_id, user_id, title):
        key = conversation_id or str(__import__("uuid").uuid4())
        self.conversations.setdefault(key, {"id": key, "user_id": user_id, "title": title, "messages": [], "created_at": __import__("datetime").datetime.now(__import__("datetime").UTC), "updated_at": __import__("datetime").datetime.now(__import__("datetime").UTC)})
        return self.conversations[key]
    async def append_conversation_message(self, conversation_id, role, content, image_base64=None, artifact=None, citations=None):
        self.conversations[conversation_id]["messages"].append({"role": role, "content": content, "created_at": __import__("datetime").datetime.now(__import__("datetime").UTC), "image_base64": image_base64, "dashboard_artifact": artifact, "citations": citations or []})
    async def get_conversation(self, conversation_id, user_id): return self.conversations.get(conversation_id)
    async def list_conversations_sql(self, user_id): return []
    async def delete_conversation_sql(self, conversation_id, user_id): return self.conversations.pop(conversation_id, None) is not None
client = TestClient(app)


from app.core.security import get_current_user


def setup_function() -> None:
    app.dependency_overrides[get_chat_assistant] = lambda: FakeAssistant()
    app.dependency_overrides[get_document_store] = lambda: FakeStore()
    app.dependency_overrides[get_current_user] = lambda: {
        "id": "test_user_id",
        "username": "testuser",
        "email": "test@example.com",
        "full_name": "Test User",
    }


def teardown_function() -> None:
    app.dependency_overrides.clear()


def test_health_endpoint() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_chat_creates_conversation_and_reply() -> None:
    response = client.post("/api/chat", json={"message": "Help me design a high scale chatbot"})
    assert response.status_code == 200

    payload = response.json()
    assert payload["conversation_id"]
    assert payload["assistant_message"]["role"] == "assistant"
    assert payload["assistant_message"]["content"] == "model reply: Help me design a high scale chatbot"
    assert len(payload["messages"]) == 2


def test_chat_stream_returns_chunks_and_done_event() -> None:
    with client.stream("POST", "/api/chat/stream", json={"message": "hello"}) as response:
        body = "".join(response.iter_text())

    assert response.status_code == 200
    assert "event: conversation" in body
    assert 'data: {"delta": "model "}' in body
    assert 'data: {"delta": "reply: "}' in body
    assert 'data: {"delta": "hello"}' in body
    assert "event: done" in body
