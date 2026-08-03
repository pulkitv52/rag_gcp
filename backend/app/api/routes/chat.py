from __future__ import annotations

import json
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from google.cloud import firestore

from app.core.config import Settings, get_settings
from app.core.firestore import get_firestore_client
from app.core.security import get_current_user
from app.core.logger import logger
from app.models.conversation import Conversation
from app.schemas.chat import (
    ChatMessage,
    ChatRequest,
    ChatResponse,
    ConversationDetail,
    ConversationSummary,
    MessageRole,
)
from app.services.assistant import (
    AssistantConfigurationError,
    AssistantResponseError,
    ChatAssistant,
    make_assistant_message,
)

router = APIRouter(prefix="/chat", tags=["chat"])


def get_chat_assistant(settings: Settings = Depends(get_settings)) -> ChatAssistant:
    return ChatAssistant(
        model=settings.nvidia_model,
        api_key=settings.nvidia_nim_api_key,
        api_base=settings.nvidia_nim_api_base,
        system_prompt=settings.assistant_system_prompt,
        timeout_seconds=settings.assistant_timeout_seconds,
        reasoning_effort=settings.nvidia_reasoning_effort,
        gemini_api_key=settings.gemini_api_key,
        gemini_model=settings.gemini_model,
    )


def _conversation_summary(conv_dict: dict) -> ConversationSummary:
    raw_messages = conv_dict.get("messages", [])
    raw_id = conv_dict.get("id")
    conv_id = uuid.UUID(raw_id) if isinstance(raw_id, str) else raw_id
    updated_at_val = conv_dict.get("updated_at")
    if isinstance(updated_at_val, str):
        updated_at_dt = datetime.fromisoformat(updated_at_val)
    elif isinstance(updated_at_val, datetime):
        updated_at_dt = updated_at_val
    else:
        updated_at_dt = datetime.now(UTC)

    return ConversationSummary(
        id=conv_id,
        title=conv_dict.get("title", "New conversation"),
        message_count=len(raw_messages),
        updated_at=updated_at_dt,
    )


def _conversation_detail(conv_dict: dict) -> ConversationDetail:
    messages = []
    for msg in conv_dict.get("messages", []):
        created_at_val = msg.get("created_at")
        if isinstance(created_at_val, str):
            created_at_dt = datetime.fromisoformat(created_at_val)
        elif isinstance(created_at_val, datetime):
            created_at_dt = created_at_val
        else:
            created_at_dt = datetime.now(UTC)

        messages.append(
            ChatMessage(
                role=MessageRole(msg["role"]),
                content=msg["content"],
                created_at=created_at_dt,
                image_base64=msg.get("image_base64")
            )
        )

    summary = _conversation_summary(conv_dict)
    return ConversationDetail(
        id=summary.id,
        title=summary.title,
        message_count=len(messages),
        updated_at=summary.updated_at,
        messages=messages,
    )


def _build_title(message: str) -> str:
    compact = " ".join(message.split())
    if len(compact) <= 48:
        return compact
    return f"{compact[:45].rstrip()}..."


async def _ensure_conversation(
    db: firestore.AsyncClient,
    conversation_id: uuid.UUID | None,
    user_id: str,
) -> dict:
    if conversation_id:
        doc = await db.collection("conversations").document(str(conversation_id)).get()
        if doc.exists:
            data = doc.to_dict()
            if data.get("user_id") == user_id:
                return data

    new_id = str(uuid.uuid4()) if not conversation_id else str(conversation_id)
    now_str = datetime.now(UTC).isoformat()
    conv_data = {
        "id": new_id,
        "user_id": user_id,
        "title": "New conversation",
        "messages": [],
        "created_at": now_str,
        "updated_at": now_str,
    }
    await db.collection("conversations").document(new_id).set(conv_data)
    return conv_data


async def _append_message(
    db: firestore.AsyncClient,
    conversation: dict,
    message: ChatMessage,
) -> dict:
    message_dict = {
        "role": message.role.value,
        "content": message.content,
        "created_at": message.created_at.isoformat() if message.created_at else datetime.now(UTC).isoformat(),
    }
    if message.image_base64:
        # Keep base64 image in Firestore if <= 250,000 chars to avoid exceeding 1MB document limit
        if len(message.image_base64) <= 250000:
            message_dict["image_base64"] = message.image_base64
        else:
            message_dict["image_base64"] = message.image_base64[:1000] + "...[attachment preserved for analysis]"

    current_messages = list(conversation.get("messages", []))
    current_messages.append(message_dict)

    title = conversation.get("title", "New conversation")
    if message.role == MessageRole.user and title == "New conversation":
        title = _build_title(message.content)

    now_str = datetime.now(UTC).isoformat()
    update_payload = {
        "messages": current_messages,
        "title": title,
        "updated_at": now_str,
    }
    await db.collection("conversations").document(conversation["id"]).update(update_payload)
    return {**conversation, **update_payload}


@router.get("/conversations", response_model=list[ConversationSummary])
async def list_conversations(
    current_user: dict = Depends(get_current_user),
    db: firestore.AsyncClient = Depends(get_firestore_client),
) -> list[ConversationSummary]:
    user_id = str(current_user["id"])
    docs = await db.collection("conversations").where(
        filter=firestore.FieldFilter("user_id", "==", user_id)
    ).get()

    convs = [doc.to_dict() for doc in docs]
    convs.sort(key=lambda item: item.get("updated_at", ""), reverse=True)
    return [_conversation_summary(conv) for conv in convs]


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
async def get_conversation(
    conversation_id: uuid.UUID,
    current_user: dict = Depends(get_current_user),
    db: firestore.AsyncClient = Depends(get_firestore_client),
) -> ConversationDetail:
    doc = await db.collection("conversations").document(str(conversation_id)).get()
    if not doc.exists:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    data = doc.to_dict()
    if data.get("user_id") != str(current_user["id"]):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    return _conversation_detail(data)


@router.post("", response_model=ChatResponse)
async def chat(
    payload: ChatRequest,
    current_user: dict = Depends(get_current_user),
    assistant: ChatAssistant = Depends(get_chat_assistant),
    db: firestore.AsyncClient = Depends(get_firestore_client),
) -> ChatResponse:
    user_id = str(current_user["id"])
    img_len = len(payload.image_base64) if payload.image_base64 else 0
    logger.info(f"Incoming chat request: user_id={user_id}, conversation_id={payload.conversation_id}, message_len={len(payload.message)}, has_image={bool(payload.image_base64)} ({img_len} chars)")
    
    conversation_dict = await _ensure_conversation(db, payload.conversation_id, user_id)
    user_message = ChatMessage(role=MessageRole.user, content=payload.message, image_base64=payload.image_base64)
    conversation_dict = await _append_message(db, conversation_dict, user_message)

    detail = _conversation_detail(conversation_dict)
    # Ensure latest message has full original base64 for LLM vision analysis
    if detail.messages and payload.image_base64:
        detail.messages[-1].image_base64 = payload.image_base64

    transient_conv = Conversation(
        id=detail.id,
        user_id=user_id,
        title=detail.title,
        messages=detail.messages,
        updated_at=detail.updated_at,
    )

    try:
        reply_text = await assistant.generate_reply(transient_conv, payload.message)
        logger.info("Assistant reply generated successfully.")
    except AssistantConfigurationError as exc:
        logger.error(f"Assistant configuration error: {exc}")
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except AssistantResponseError as exc:
        logger.error(f"Assistant response error: {exc}")
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:
        logger.error(f"Unexpected assistant error: {exc}")
        raise HTTPException(status_code=502, detail="Assistant provider request failed.") from exc

    assistant_message = make_assistant_message(reply_text)
    updated_conv_dict = await _append_message(db, conversation_dict, assistant_message)

    return ChatResponse(
        conversation_id=uuid.UUID(updated_conv_dict["id"]),
        assistant_message=assistant_message,
        messages=_conversation_detail(updated_conv_dict).messages,
    )


@router.post("/stream")
async def chat_stream(
    payload: ChatRequest,
    current_user: dict = Depends(get_current_user),
    assistant: ChatAssistant = Depends(get_chat_assistant),
    db: firestore.AsyncClient = Depends(get_firestore_client),
) -> StreamingResponse:
    user_id = str(current_user["id"])
    img_len = len(payload.image_base64) if payload.image_base64 else 0
    logger.info(f"Incoming chat stream request: user_id={user_id}, conversation_id={payload.conversation_id}, message_len={len(payload.message)}, has_image={bool(payload.image_base64)} ({img_len} chars)")
    
    conversation_dict = await _ensure_conversation(db, payload.conversation_id, user_id)
    user_message = ChatMessage(role=MessageRole.user, content=payload.message, image_base64=payload.image_base64)
    conversation_dict = await _append_message(db, conversation_dict, user_message)

    async def event_source() -> AsyncIterator[str]:
        yield _sse("conversation", {"conversation_id": conversation_dict["id"]})
        
        detail = _conversation_detail(conversation_dict)
        if detail.messages and payload.image_base64:
            detail.messages[-1].image_base64 = payload.image_base64

        transient_conv = Conversation(
            id=detail.id,
            user_id=user_id,
            title=detail.title,
            messages=detail.messages,
            updated_at=detail.updated_at,
        )

        buffer = ""
        try:
            async for chunk in assistant.stream_reply(transient_conv, payload.message):
                buffer += chunk
                yield _sse("delta", {"delta": chunk})
        except AssistantConfigurationError as exc:
            logger.error(f"Stream Assistant configuration error: {exc}")
            yield _sse("error", {"detail": str(exc)})
            return
        except AssistantResponseError as exc:
            logger.error(f"Stream Assistant response error: {exc}")
            yield _sse("error", {"detail": str(exc)})
            return
        except Exception as exc:
            logger.error(f"Stream Unexpected assistant error: {exc}")
            yield _sse("error", {"detail": "Assistant provider request failed."})
            return

        logger.info(f"Stream completed. Reply size: {len(buffer)} characters.")

        assistant_message = make_assistant_message(buffer)
        await _append_message(db, conversation_dict, assistant_message)
        yield _sse("done", {"reply": buffer, "conversation_id": conversation_dict["id"]})

    return StreamingResponse(event_source(), media_type="text/event-stream")


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(
    conversation_id: uuid.UUID,
    current_user: dict = Depends(get_current_user),
    db: firestore.AsyncClient = Depends(get_firestore_client),
) -> None:
    doc_ref = db.collection("conversations").document(str(conversation_id))
    doc = await doc_ref.get()
    if not doc.exists:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")

    data = doc.to_dict()
    if data.get("user_id") != str(current_user["id"]):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")

    await doc_ref.delete()


def _sse(event: str, payload: dict[str, str]) -> str:
    return f"event: {event}\ndata: {json.dumps(payload)}\n\n"
