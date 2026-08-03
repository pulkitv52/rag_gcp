from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import TYPE_CHECKING
import httpx
import litellm

from app.core.logger import logger

if TYPE_CHECKING:
    from app.models.conversation import Conversation

from app.schemas.chat import ChatMessage, MessageRole


class AssistantConfigurationError(RuntimeError):
    pass


class AssistantResponseError(RuntimeError):
    pass


class ChatAssistant:
    def __init__(
        self,
        *,
        model: str,
        api_key: str | None,
        api_base: str,
        system_prompt: str,
        timeout_seconds: float = 60.0,
        reasoning_effort: str = "medium",
        gemini_api_key: str | None = None,
        gemini_model: str = "gemini/gemini-2.5-flash",
    ) -> None:
        self.model = model.removeprefix("nvidia_nim/")
        self.api_key = api_key
        self.api_base = api_base.rstrip("/")
        self.system_prompt = system_prompt
        self.timeout_seconds = timeout_seconds
        self.reasoning_effort = reasoning_effort
        self.gemini_api_key = gemini_api_key
        self.gemini_model = gemini_model

    async def generate_reply(self, conversation: Conversation, user_message: str) -> str:
        self._ensure_configured()

        if self.gemini_api_key:
            payload_messages = self._build_messages_multimodal(conversation, user_message)
            fallback_models = [
                self.gemini_model,
                "gemini/gemini-1.5-flash",
                "gemini/gemini-2.0-flash",
            ]
            # Deduplicate models preserving order
            models_to_try = list(dict.fromkeys(fallback_models))

            for model_name in models_to_try:
                logger.info(f"Generating reply using Gemini model={model_name}. History size: {len(payload_messages)} messages.")
                try:
                    response = await litellm.acompletion(
                        model=model_name,
                        messages=payload_messages,
                        api_key=self.gemini_api_key,
                    )
                    content = response.choices[0].message.content.strip()
                    logger.info(f"Gemini model {model_name} response generated successfully ({len(content)} chars).")
                    return content
                except Exception as exc:
                    logger.warning(f"Gemini API model {model_name} failed: {exc}. Trying next fallback...")

        # Fallback to Nvidia NIM
        if self.api_key:
            payload = {
                "model": self.model,
                "messages": self._build_messages(conversation, user_message),
            }
            logger.info(f"Generating reply using NVIDIA NIM model={self.model}. History size: {len(payload['messages'])} messages.")
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                try:
                    response = await client.post(
                        f"{self.api_base}/chat/completions",
                        headers=self._headers(),
                        json=payload,
                    )
                    response.raise_for_status()
                    data = response.json()
                    content = data["choices"][0]["message"]["content"]
                    if isinstance(content, str) and content.strip():
                        logger.info(f"NVIDIA response generated successfully ({len(content.strip())} chars).")
                        return content.strip()
                except Exception as exc:
                    logger.error(f"NVIDIA NIM API request failed: {exc}")

        raise AssistantResponseError("The AI models are currently experiencing high demand. Please try again in a few moments.")

    async def stream_reply(self, conversation: Conversation, user_message: str) -> AsyncIterator[str]:
        self._ensure_configured()

        if self.gemini_api_key:
            payload_messages = self._build_messages_multimodal(conversation, user_message)
            fallback_models = [
                self.gemini_model,
                "gemini/gemini-1.5-flash",
                "gemini/gemini-2.0-flash",
            ]
            models_to_try = list(dict.fromkeys(fallback_models))

            for model_name in models_to_try:
                logger.info(f"Streaming reply using Gemini model={model_name}. History size: {len(payload_messages)} messages.")
                try:
                    response = await litellm.acompletion(
                        model=model_name,
                        messages=payload_messages,
                        api_key=self.gemini_api_key,
                        stream=True,
                    )
                    chunk_count = 0
                    async for chunk in response:
                        content = chunk.choices[0].delta.content or ""
                        if content:
                            chunk_count += 1
                            yield content
                    logger.info(f"Gemini model {model_name} streaming completed. Emitted {chunk_count} text chunks.")
                    return
                except Exception as exc:
                    logger.warning(f"Gemini streaming model {model_name} failed: {exc}. Trying next fallback...")

        # Fallback Nvidia NIM streaming simulation
        if self.api_key:
            logger.info(f"Streaming reply using NVIDIA NIM model={self.model} (fallback simulation).")
            reply = await self.generate_reply(conversation, user_message)
            chunk_count = 0
            for chunk in self.chunk_text(reply):
                chunk_count += 1
                yield chunk
            logger.info(f"NVIDIA streaming simulation completed. Emitted {chunk_count} chunks.")
            return

        raise AssistantResponseError("The AI models are currently experiencing high demand. Please try again in a few moments.")

    def _build_messages(self, conversation: Conversation, user_message: str) -> list[dict[str, str]]:
        messages: list[dict[str, str]] = [
            {"role": MessageRole.system.value, "content": self.system_prompt}
        ]
        messages.extend(
            {
                "role": message.role.value,
                "content": message.content,
            }
            for message in conversation.messages
            if message.role in {MessageRole.system, MessageRole.user, MessageRole.assistant}
        )

        if not conversation.messages or conversation.messages[-1].content != user_message:
            messages.append({"role": MessageRole.user.value, "content": user_message})

        return messages

    def _build_messages_multimodal(self, conversation: Conversation, user_message: str) -> list[dict]:
        messages = [
            {"role": "system", "content": self.system_prompt}
        ]
        for msg in conversation.messages:
            if msg.role not in {MessageRole.system, MessageRole.user, MessageRole.assistant}:
                continue
            
            role = msg.role.value
            if role == "user" and getattr(msg, "image_base64", None):
                content_parts = [{"type": "text", "text": msg.content}]
                content_parts.append({
                    "type": "image_url",
                    "image_url": {"url": msg.image_base64}
                })
                messages.append({"role": role, "content": content_parts})
            else:
                messages.append({"role": role, "content": msg.content})

        if not conversation.messages or conversation.messages[-1].content != user_message:
            latest_image = getattr(conversation.messages[-1], "image_base64", None) if conversation.messages else None
            if latest_image:
                content_parts = [{"type": "text", "text": user_message}]
                content_parts.append({
                    "type": "image_url",
                    "image_url": {"url": latest_image}
                })
                messages.append({"role": "user", "content": content_parts})
            else:
                messages.append({"role": "user", "content": user_message})
                
        return messages

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    def _ensure_configured(self) -> None:
        if not self.api_key and not self.gemini_api_key:
            raise AssistantConfigurationError("Neither GEMINI_API_KEY nor NVIDIA_NIM_API_KEY is configured.")

    @staticmethod
    def chunk_text(text: str, chunk_size: int = 32) -> list[str]:
        return [text[index : index + chunk_size] for index in range(0, len(text), chunk_size)] or [text]


def make_assistant_message(content: str) -> ChatMessage:
    return ChatMessage(role=MessageRole.assistant, content=content)
