from __future__ import annotations

import asyncio
import base64
import hashlib
import mimetypes
import json
import re
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response, StreamingResponse

from app.core.config import Settings, get_settings
from app.core.database import get_document_store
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
from app.services.document_rag import DocumentRagError, DocumentRagService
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
    return f"{message}\n\n[Document RAG context from attached file: {file_name}]\nUse the attached document as the primary source. Ground your answer in its contents, state when the answer is not present, and do not invent missing details.\n\n{document_text}"


def _is_document_file(file_name: str | None) -> bool:
    return bool(file_name and file_name.lower().endswith((".pdf", ".docx")))


async def _persist_attachment(db: Any, conversation_id: str, user_id: str, file_base64: str | None, file_name: str | None) -> None:
    if not file_base64 or not file_name:
        return
    try:
        raw = base64.b64decode(file_base64)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Attachment payload is invalid") from exc
    content_type = mimetypes.guess_type(file_name)[0] or "application/octet-stream"
    preview_text = _extract_uploaded_document(file_base64, file_name) if _is_document_file(file_name) else None
    await db.store_attachment(conversation_id, user_id, file_name, content_type, raw, hashlib.sha256(raw).hexdigest(), preview_text)

def _stored_file_base64(file_base64: str | None, file_name: str | None) -> str | None:
    return None if _is_document_file(file_name) else file_base64

async def _document_rag_prompt(user_id: str, conversation_id: str, payload: ChatRequest, settings: Settings, document_text: str) -> tuple[str, list[dict[str, Any]]]:
    if not payload.document_rag_enabled:
        return _build_document_prompt(payload.message, payload.file_base64, payload.file_name, document_text), []
    service = DocumentRagService(get_document_store(), settings)
    if payload.file_base64 and _is_document_file(payload.file_name):
        await service.index(user_id, conversation_id, payload.file_name or "document", document_text)
    context, citations = await service.context(user_id, conversation_id, payload.message)
    return (f"{payload.message}\n\n{context}" if context else payload.message), citations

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
                citations=msg.get("citations", []),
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


async def _ensure_conversation(db: Any, conversation_id: uuid.UUID | None, user_id: str) -> dict[str, Any]:
    return await db.create_or_get_conversation(str(conversation_id) if conversation_id else None, user_id, "New conversation")


async def _append_message(db: Any, conversation: dict[str, Any], message: ChatMessage) -> dict[str, Any]:
    await db.append_conversation_message(
        conversation["id"], message.role.value, message.content, message.image_base64,
        message.dashboard_artifact, message.citations,
    )
    updated = await db.get_conversation(conversation["id"], conversation["user_id"])
    if not updated:
        raise RuntimeError("Conversation was deleted while saving a message")
    return updated

async def _trigger_background_memory_extraction(
    db: Any,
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
async def list_conversations(current_user: dict = Depends(get_current_user), db: Any = Depends(get_document_store)) -> list[ConversationSummary]:
    if db is None: raise HTTPException(status_code=503, detail="Cloud SQL persistence is not configured")
    rows = await db.list_conversations_sql(str(current_user.get("sql_id") or current_user["id"]))
    return [ConversationSummary(id=uuid.UUID(row["id"]), title=row["title"], message_count=row["message_count"], updated_at=row["updated_at"]) for row in rows]


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
async def get_conversation(conversation_id: uuid.UUID, current_user: dict = Depends(get_current_user), db: Any = Depends(get_document_store)) -> ConversationDetail:
    if db is None: raise HTTPException(status_code=503, detail="Cloud SQL persistence is not configured")
    data = await db.get_conversation(str(conversation_id), str(current_user.get("sql_id") or current_user["id"]))
    if not data: raise HTTPException(status_code=404, detail="Conversation not found")
    return _conversation_detail(data)

@router.post("", response_model=ChatResponse)
async def chat(
    payload: ChatRequest,
    current_user: dict = Depends(get_current_user),
    assistant: ChatAssistant = Depends(get_chat_assistant),
    settings: Settings = Depends(get_settings),
    db: Any = Depends(get_document_store),
) -> ChatResponse:
    if db is None: raise HTTPException(status_code=503, detail="Cloud SQL persistence is not configured")
    user_id = str(current_user.get("sql_id") or current_user["id"])
    if payload.document_rag_enabled and payload.file_base64 and not _is_document_file(payload.file_name):
        raise HTTPException(status_code=400, detail="Document RAG requires an attached PDF or DOCX file.")
    logger.info(
        f"Incoming chat request: user_id={user_id}, conversation_id={payload.conversation_id}, message_len={len(payload.message)}"
    )

    user_memories = await get_user_memories(db, user_id)
    conversation_dict = await _ensure_conversation(db, payload.conversation_id, user_id)
    await _persist_attachment(db, conversation_dict["id"], user_id, payload.file_base64, payload.file_name)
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
    try:
        assistant_prompt, rag_citations = await _document_rag_prompt(user_id, conversation_dict["id"], payload, settings, ocr_text)
    except DocumentRagError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    if _is_ocr_request(payload.message) and _is_document_file(payload.file_name):
        reply_text = ocr_text or "No readable text was found in the attached document."
        assistant_message = make_assistant_message(reply_text)
        assistant_message.citations = rag_citations + getattr(assistant, "last_web_citations", [])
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
    assistant_message.citations = rag_citations + getattr(assistant, "last_web_citations", [])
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
    db: Any = Depends(get_document_store),
) -> StreamingResponse:
    if db is None: raise HTTPException(status_code=503, detail="Cloud SQL persistence is not configured")
    user_id = str(current_user.get("sql_id") or current_user["id"])
    if payload.document_rag_enabled and payload.file_base64 and not _is_document_file(payload.file_name):
        raise HTTPException(status_code=400, detail="Document RAG requires an attached PDF or DOCX file.")
    logger.info(
        f"Incoming chat stream request: user_id={user_id}, conversation_id={payload.conversation_id}, message_len={len(payload.message)}"
    )

    user_memories = await get_user_memories(db, user_id)
    conversation_dict = await _ensure_conversation(db, payload.conversation_id, user_id)
    await _persist_attachment(db, conversation_dict["id"], user_id, payload.file_base64, payload.file_name)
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

        try:
            assistant_prompt, rag_citations = await _document_rag_prompt(user_id, conversation_dict["id"], payload, settings, ocr_text)
        except DocumentRagError as exc:
            yield _sse("error", {"detail": str(exc)})
            return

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
        assistant_message.citations = rag_citations + getattr(assistant, "last_web_citations", [])
        await _append_message(db, conversation_dict, assistant_message)

        asyncio.create_task(
            _trigger_background_memory_extraction(db, user_id, payload.message, buffer, settings.gemini_api_key)
        )

        yield _sse("done", {"reply": buffer, "conversation_id": conversation_dict["id"], "citations": assistant_message.citations})

    return StreamingResponse(event_source(), media_type="text/event-stream")


@router.get("/conversations/{conversation_id}/attachments")
async def list_attachments(conversation_id: uuid.UUID, current_user: dict = Depends(get_current_user), db: Any = Depends(get_document_store)) -> list[dict[str, Any]]:
    if db is None: raise HTTPException(status_code=503, detail="Cloud SQL persistence is not configured")
    return await db.list_attachments(str(conversation_id), str(current_user.get("sql_id") or current_user["id"]))

@router.get("/attachments")
async def list_user_attachments(current_user: dict = Depends(get_current_user), db: Any = Depends(get_document_store)) -> list[dict[str, Any]]:
    if db is None: raise HTTPException(status_code=503, detail="Cloud SQL persistence is not configured")
    return await db.list_user_attachments(str(current_user.get("sql_id") or current_user["id"]))
@router.get("/attachments/{attachment_id}/download")
async def download_attachment(attachment_id: uuid.UUID, current_user: dict = Depends(get_current_user), db: Any = Depends(get_document_store)) -> Response:
    if db is None: raise HTTPException(status_code=503, detail="Cloud SQL persistence is not configured")
    item = await db.get_attachment(str(attachment_id), str(current_user.get("sql_id") or current_user["id"]))
    if not item: raise HTTPException(status_code=404, detail="Attachment not found")
    return Response(item["content"], media_type=item["content_type"], headers={"Content-Disposition": f'attachment; filename="{item["original_name"]}"'})
@router.get("/attachments/{attachment_id}/preview")
async def preview_attachment(attachment_id: uuid.UUID, current_user: dict = Depends(get_current_user), db: Any = Depends(get_document_store)) -> dict[str, str]:
    if db is None: raise HTTPException(status_code=503, detail="Cloud SQL persistence is not configured")
    item = await db.get_attachment(str(attachment_id), str(current_user.get("sql_id") or current_user["id"]))
    if not item: raise HTTPException(status_code=404, detail="Attachment not found")
    return {"text": item.get("preview_text") or ""}
@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(conversation_id: uuid.UUID, current_user: dict = Depends(get_current_user), db: Any = Depends(get_document_store)) -> None:
    if db is None: raise HTTPException(status_code=503, detail="Cloud SQL persistence is not configured")
    deleted = await db.delete_conversation_sql(str(conversation_id), str(current_user.get("sql_id") or current_user["id"]))
    if not deleted: raise HTTPException(status_code=404, detail="Conversation not found")

def _sse(event: str, payload: dict[str, str]) -> str:
    return f"event: {event}\ndata: {json.dumps(payload)}\n\n"
















