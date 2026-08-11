from __future__ import annotations

import asyncio
import json
import re
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from google.cloud import firestore

from app.core.config import Settings, get_settings
from app.core.firestore import get_firestore_client
from app.core.logger import logger
from app.core.security import get_current_user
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
from app.services.memory import (
    extract_user_memories,
    get_user_memories,
    save_user_memory,
)
from app.services.document_parser import extract_document_text
from app.services.orchestrator import run_orchestration_pipeline

router = APIRouter(prefix="/chat", tags=["chat"])

def _extract_uploaded_document(file_base64: str | None, file_name: str | None) -> str:
    if not file_base64 or not _is_document_file(file_name):
        return ""
    try:
        return extract_document_text(file_base64, file_name or "")
    except Exception as exc:
        logger.warning(f"Document extraction failed for {file_name}: {exc}")
        raise HTTPException(status_code=400, detail=f"Unable to read {file_name}. Please check that the document is valid.") from exc


def _is_ocr_request(message: str) -> bool:
    return bool(re.search(r"\b(ocr|extract text|extracted text|read the text)\b", message.lower()))


def _build_document_prompt(message: str, file_base64: str | None, file_name: str | None, document_text: str | None = None) -> str:
    if document_text is None:
        document_text = _extract_uploaded_document(file_base64, file_name)
    if not document_text:
        return message
    return f"{message}\n\n[Attached document: {file_name}]\n{document_text}"


def _is_document_file(file_name: str | None) -> bool:
    return bool(file_name and file_name.lower().endswith((".pdf", ".docx")))


def _stored_file_base64(file_base64: str | None, file_name: str | None) -> str | None:
    return None if _is_document_file(file_name) else file_base64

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


def _conversation_summary(conv_dict: dict[str, Any]) -> ConversationSummary:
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


def _conversation_detail(conv_dict: dict[str, Any]) -> ConversationDetail:
    raw_messages = conv_dict.get("messages", [])
    messages: list[ChatMessage] = []

    for msg in raw_messages:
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
                image_base64=msg.get("image_base64"),
                file_base64=msg.get("file_base64"),
                file_name=msg.get("file_name"),
                dashboard_artifact=msg.get("dashboard_artifact"),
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


def _build_dashboard_artifact(event_data: dict[str, Any]) -> dict[str, Any] | None:
    if not (event_data.get("eda_logs") or event_data.get("visualizations") or event_data.get("ml_metrics")):
        return None

    return {
        "id": f"dashboard-{uuid.uuid4()}",
        "type": "dashboard",
        "title": "Data Science Report & Dashboard",
        "content": json.dumps(
            {
                "eda_logs": event_data.get("eda_logs"),
                "eda_stderr": event_data.get("eda_stderr"),
                "eda_exit_code": event_data.get("eda_exit_code"),
                "eda_script": event_data.get("eda_script"),
                "plot_script": event_data.get("plot_script"),
                "ml_script": event_data.get("ml_script"),
                "visualizations": event_data.get("visualizations"),
                "ml_metrics": event_data.get("ml_metrics"),
            }
        ),
    }


async def _ensure_conversation(
    db: firestore.AsyncClient,
    conversation_id: uuid.UUID | None,
    user_id: str,
) -> dict[str, Any]:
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

    try:
        if conversation_id:
            doc = await db.collection("conversations").document(str(conversation_id)).get()
            if doc.exists:
                data = doc.to_dict() or {}
                if data.get("user_id") == user_id:
                    return data
        await db.collection("conversations").document(new_id).set(conv_data, merge=True)
    except Exception as exc:
        logger.error(f"Firestore _ensure_conversation notice: {exc}")

    return conv_data


async def _append_message(
    db: firestore.AsyncClient,
    conversation: dict[str, Any],
    message: ChatMessage,
) -> dict[str, Any]:
    message_dict: dict[str, Any] = {
        "role": message.role.value,
        "content": message.content,
        "created_at": message.created_at.isoformat() if message.created_at else datetime.now(UTC).isoformat(),
    }
    if message.image_base64:
        if len(message.image_base64) <= 250000:
            message_dict["image_base64"] = message.image_base64
        else:
            message_dict["image_base64"] = message.image_base64[:1000] + "...[attachment preserved for analysis]"
    if message.file_base64:
        message_dict["file_base64"] = message.file_base64
    if message.file_name:
        message_dict["file_name"] = message.file_name
    if message.dashboard_artifact:
        message_dict["dashboard_artifact"] = message.dashboard_artifact

    current_messages = list(conversation.get("messages", []))
    current_messages.append(message_dict)

    title = conversation.get("title", "New conversation")
    if message.role == MessageRole.user and title == "New conversation":
        title = _build_title(message.content)

    now_str = datetime.now(UTC).isoformat()
    update_payload = {
        "title": title,
        "messages": current_messages,
        "updated_at": now_str,
    }

    try:
        conv_id = str(conversation.get("id"))
        await db.collection("conversations").document(conv_id).set(update_payload, merge=True)
    except Exception as exc:
        logger.error(f"Firestore _append_message notice: {exc}")

    conversation["title"] = title
    conversation["messages"] = current_messages
    conversation["updated_at"] = now_str
    return conversation


async def _trigger_background_memory_extraction(
    db: firestore.AsyncClient,
    user_id: str,
    user_message: str,
    assistant_reply: str,
    gemini_api_key: str | None,
) -> None:
    """Helper background coroutine to extract & save new memories asynchronously."""
    try:
        memories = await extract_user_memories(user_message, assistant_reply, gemini_api_key)
        for mem in memories:
            await save_user_memory(db, user_id, mem)
    except Exception as exc:
        logger.warning(f"Background memory extraction failed: {exc}")


@router.get("/conversations", response_model=list[ConversationSummary])
async def list_conversations(
    current_user: dict = Depends(get_current_user),
    db: firestore.AsyncClient = Depends(get_firestore_client),
) -> list[ConversationSummary]:
    user_id = str(current_user["id"])
    docs = await db.collection("conversations").where("user_id", "==", user_id).get()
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
    settings: Settings = Depends(get_settings),
    db: firestore.AsyncClient = Depends(get_firestore_client),
) -> ChatResponse:
    user_id = str(current_user["id"])
    logger.info(
        f"Incoming chat request: user_id={user_id}, conversation_id={payload.conversation_id}, message_len={len(payload.message)}"
    )

    user_memories = await get_user_memories(db, user_id)
    conversation_dict = await _ensure_conversation(db, payload.conversation_id, user_id)
    user_message = ChatMessage(role=MessageRole.user, content=payload.message, image_base64=payload.image_base64)
    conversation_dict = await _append_message(db, conversation_dict, user_message)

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

    ocr_text = _extract_uploaded_document(payload.file_base64, payload.file_name)
    assistant_prompt = _build_document_prompt(payload.message, payload.file_base64, payload.file_name, ocr_text)

    if _is_ocr_request(payload.message) and _is_document_file(payload.file_name):
        reply_text = ocr_text or "No readable text was found in the attached document."
        assistant_message = make_assistant_message(reply_text)
        updated_conv_dict = await _append_message(db, conversation_dict, assistant_message)
        return ChatResponse(
            conversation_id=uuid.UUID(updated_conv_dict["id"]),
            assistant_message=assistant_message,
            messages=_conversation_detail(updated_conv_dict).messages,
        )

    try:
        reply_text = await assistant.generate_reply(
            transient_conv,
            assistant_prompt,
            user_memories=user_memories,
            web_search_enabled=payload.web_search_enabled,
        )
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

    if _is_ocr_request(payload.message) and _is_document_file(payload.file_name):
        reply_text = ocr_text or "No readable text was found in the attached document."

    assistant_message = make_assistant_message(reply_text)
    updated_conv_dict = await _append_message(db, conversation_dict, assistant_message)

    asyncio.create_task(
        _trigger_background_memory_extraction(db, user_id, payload.message, reply_text, settings.gemini_api_key)
    )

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
    settings: Settings = Depends(get_settings),
    db: firestore.AsyncClient = Depends(get_firestore_client),
) -> StreamingResponse:
    user_id = str(current_user["id"])
    logger.info(
        f"Incoming chat stream request: user_id={user_id}, conversation_id={payload.conversation_id}, message_len={len(payload.message)}"
    )

    user_memories = await get_user_memories(db, user_id)
    conversation_dict = await _ensure_conversation(db, payload.conversation_id, user_id)
    user_message = ChatMessage(
        role=MessageRole.user,
        content=payload.message,
        image_base64=payload.image_base64,
        file_base64=_stored_file_base64(payload.file_base64, payload.file_name),
        file_name=payload.file_name,
    )
    conversation_dict = await _append_message(db, conversation_dict, user_message)

    async def event_source() -> AsyncIterator[str]:
        yield _sse("conversation", {"conversation_id": conversation_dict["id"]})

        detail = _conversation_detail(conversation_dict)
        if detail.messages:
            if payload.image_base64:
                detail.messages[-1].image_base64 = payload.image_base64
            if payload.file_base64 and not _is_document_file(payload.file_name):
                detail.messages[-1].file_base64 = payload.file_base64
                detail.messages[-1].file_name = payload.file_name

        transient_conv = Conversation(
            id=detail.id,
            user_id=user_id,
            title=detail.title,
            messages=detail.messages,
            updated_at=detail.updated_at,
        )

        ocr_text = _extract_uploaded_document(payload.file_base64, payload.file_name)
        if _is_ocr_request(payload.message) and _is_document_file(payload.file_name):
            ocr_reply = ocr_text or "No readable text was found in the attached document."
            await _append_message(db, conversation_dict, make_assistant_message(ocr_reply))
            yield _sse("delta", {"delta": ocr_reply})
            yield _sse("done", {"reply": ocr_reply, "conversation_id": conversation_dict["id"]})
            return

        assistant_prompt = _build_document_prompt(payload.message, payload.file_base64, payload.file_name, ocr_text)

        final_agent_response: str | None = None
        latest_dashboard_event: dict[str, Any] | None = None
        is_complex = False

        is_dataset = (payload.file_name or "").lower().endswith((".csv", ".xlsx", ".xls"))
        if payload.agent_team_enabled and (not payload.file_base64 or is_dataset):
            try:
                async for raw_sse in run_orchestration_pipeline(
                    assistant_prompt,
                    settings.gemini_api_key,
                    file_base64=payload.file_base64,
                    file_name=payload.file_name,
                ):
                    yield raw_sse
                    try:
                        event_data = json.loads(raw_sse.strip().removeprefix("data: "))
                        if event_data.get("type") == "agent_done":
                            is_complex = not event_data.get("simple_response", True)
                            if is_complex:
                                final_agent_response = event_data.get("final_response")
                                latest_dashboard_event = event_data
                    except Exception:
                        pass
            except Exception as exc:
                logger.warning(f"[Orchestrator] Pipeline error, falling back to direct: {exc}")

            if is_complex and final_agent_response:
                logger.info(f"[Orchestrator] Multi-agent response ({len(final_agent_response)} chars) saved.")
                assistant_message = make_assistant_message(final_agent_response)
                assistant_message.dashboard_artifact = (
                    _build_dashboard_artifact(latest_dashboard_event) if latest_dashboard_event else None
                )
                await _append_message(db, conversation_dict, assistant_message)
                asyncio.create_task(
                    _trigger_background_memory_extraction(
                        db, user_id, payload.message, final_agent_response, settings.gemini_api_key
                    )
                )
                yield _sse("done", {"reply": final_agent_response, "conversation_id": conversation_dict["id"]})
                return

        buffer = ""
        try:
            async for chunk in assistant.stream_reply(
                transient_conv,
                assistant_prompt,
                user_memories=user_memories,
                web_search_enabled=payload.web_search_enabled,
            ):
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
        if not buffer.strip():
            logger.error("Assistant stream completed without any text content.")
            yield _sse("error", {"detail": "The assistant returned an empty response. Please try again."})
            return

        assistant_message = make_assistant_message(buffer)
        await _append_message(db, conversation_dict, assistant_message)

        asyncio.create_task(
            _trigger_background_memory_extraction(db, user_id, payload.message, buffer, settings.gemini_api_key)
        )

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













