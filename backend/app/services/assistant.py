from __future__ import annotations

import json
import re
from urllib.parse import urlparse
from collections.abc import AsyncIterator
from typing import TYPE_CHECKING, Any
import httpx
import litellm

from app.core.logger import logger
from app.services.tools import TOOL_SCHEMAS, execute_tool_call, fetch_url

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
        gemini_model: str = "vertex_ai/gemini-3.5-flash",
    ) -> None:
        self.model = model.removeprefix("nvidia_nim/")
        self.api_key = api_key
        self.api_base = api_base.rstrip("/")
        self.system_prompt = system_prompt
        self.timeout_seconds = timeout_seconds
        self.reasoning_effort = reasoning_effort
        self.gemini_api_key = gemini_api_key
        self.gemini_model = gemini_model
        self.last_web_citations: list[dict[str, str]] = []

    async def _add_direct_url_context(self, user_message: str) -> str:
        """Fetch pasted URLs so answers are grounded in the page, never guessed."""
        self.last_web_citations = []
        urls = re.findall(r"https?://[^\s<>\]\[\)]+", user_message)
        if not urls:
            return user_message
        url = urls[0].rstrip(".,;:!?")
        page_text = await fetch_url(url)
        if page_text.startswith(("HTTP Error", "Failed to fetch", "No readable text")):
            return f"{user_message}\n\n[URL ACCESS RESULT]\nThe supplied URL could not be read: {page_text}. State this clearly; do not infer or invent page contents."
        hostname = urlparse(url).netloc or url
        self.last_web_citations = [{
            "kind": "web",
            "label": hostname,
            "url": url,
            "excerpt": page_text[:300],
        }]
        return (
            f"{user_message}\n\n[VERIFIED PAGE CONTENT FROM {url}]\n{page_text}\n\n"
            "Answer from the verified page content above. Summarize what the page actually says; "
            "do not speculate about sections, technologies, or information that is not present."
        )
    async def generate_reply(
        self,
        conversation: Conversation,
        user_message: str,
        user_memories: list[dict[str, Any]] | None = None,
        web_search_enabled: bool = False,
    ) -> str:
        self._ensure_configured()
        user_message = await self._add_direct_url_context(user_message)

        if self.gemini_api_key:
            payload_messages = self._build_messages_multimodal(conversation, user_message, user_memories)
            fallback_models = [
                self.gemini_model,
                "vertex_ai/gemini-3.5-flash",
                "vertex_ai/gemini-3.5-flash",
            ]
            models_to_try = list(dict.fromkeys(fallback_models))

            for model_name in models_to_try:
                logger.info(f"Generating reply using Gemini model={model_name}. History size: {len(payload_messages)} messages.")
                try:
                    response = await litellm.acompletion(
                        model=model_name,
                        messages=payload_messages,
                        tools=TOOL_SCHEMAS if web_search_enabled else [],
                        api_key=self.gemini_api_key,
                    )
                    
                    message = response.choices[0].message
                    if hasattr(message, "tool_calls") and message.tool_calls:
                        payload_messages.append(message.model_dump() if hasattr(message, "model_dump") else message)
                        for tool_call in message.tool_calls:
                            func_name = tool_call.function.name
                            func_args = json.loads(tool_call.function.arguments or "{}")
                            logger.info(f"ReAct Tool Call detected: {func_name}({func_args})")
                            tool_result = await execute_tool_call(func_name, func_args)
                            if func_name == "web_search" and isinstance(tool_result, list):
                                self.last_web_citations = [
                                    {"kind": "web", "label": str(item.get("title") or item.get("url")), "url": str(item.get("url")), "excerpt": str(item.get("snippet") or "")}
                                    for item in tool_result if isinstance(item, dict) and item.get("url")
                                ]
                            
                            payload_messages.append({
                                "role": "tool",
                                "tool_call_id": tool_call.id,
                                "name": func_name,
                                "content": json.dumps(tool_result) if isinstance(tool_result, (dict, list)) else str(tool_result),
                            })

                        second_response = await litellm.acompletion(
                            model=model_name,
                            messages=payload_messages,
                            api_key=self.gemini_api_key,
                        )
                        content = second_response.choices[0].message.content.strip()
                        return content

                    content = (message.content or "").strip()
                    logger.info(f"Gemini model {model_name} response generated successfully ({len(content)} chars).")
                    return content
                except Exception as exc:
                    logger.warning(f"Gemini API model {model_name} failed: {exc}. Trying next fallback...")

        if self.api_key:
            payload = {
                "model": self.model,
                "messages": self._build_messages(conversation, user_message, user_memories),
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

    async def stream_reply(
        self,
        conversation: Conversation,
        user_message: str,
        user_memories: list[dict[str, Any]] | None = None,
        web_search_enabled: bool = False,
    ) -> AsyncIterator[str]:
        self._ensure_configured()

        if re.search(r"https?://[^\s<>\]\[\)]+", user_message) and self.gemini_api_key:
            reply = await self.generate_reply(conversation, user_message, user_memories=user_memories, web_search_enabled=web_search_enabled)
            for chunk in self.chunk_text(reply):
                yield chunk
            return

        # Resolve web-search tool calls before emitting the UI stream.
        if web_search_enabled and self.gemini_api_key:
            reply = await self.generate_reply(
                conversation,
                user_message,
                user_memories=user_memories,
                web_search_enabled=True,
            )
            for chunk in self.chunk_text(reply):
                yield chunk
            return

        if self.gemini_api_key:
            payload_messages = self._build_messages_multimodal(conversation, user_message, user_memories)
            fallback_models = [
                self.gemini_model,
                "vertex_ai/gemini-3.5-flash",
                "vertex_ai/gemini-3.5-flash",
            ]
            models_to_try = list(dict.fromkeys(fallback_models))

            for model_name in models_to_try:
                logger.info(f"Streaming reply using Gemini model={model_name}. History size: {len(payload_messages)} messages.")
                try:
                    response = await litellm.acompletion(
                        model=model_name,
                        messages=payload_messages,
                        tools=TOOL_SCHEMAS if web_search_enabled else [],
                        api_key=self.gemini_api_key,
                        stream=True,
                    )
                    chunk_count = 0
                    async for chunk in response:
                        delta = chunk.choices[0].delta
                        content = getattr(delta, "content", None) or ""
                        if content:
                            chunk_count += 1
                            yield content
                    logger.info(f"Gemini model {model_name} streaming completed. Emitted {chunk_count} text chunks.")
                    if chunk_count == 0:
                        raise AssistantResponseError(
                            f"Gemini model {model_name} returned no text content."
                        )
                    return
                except Exception as exc:
                    logger.warning(f"Gemini streaming model {model_name} failed: {exc}. Trying next fallback...")

        if self.api_key:
            logger.info(f"Streaming reply using NVIDIA NIM model={self.model} (fallback simulation).")
            reply = await self.generate_reply(conversation, user_message, user_memories)
            chunk_count = 0
            for chunk in self.chunk_text(reply):
                chunk_count += 1
                yield chunk
            logger.info(f"NVIDIA streaming simulation completed. Emitted {chunk_count} chunks.")
            return

        raise AssistantResponseError("The AI models are currently experiencing high demand. Please try again in a few moments.")

    def _build_messages(
        self,
        conversation: Conversation,
        user_message: str,
        user_memories: list[dict[str, Any]] | None = None,
        web_search_enabled: bool = False,
    ) -> list[dict[str, str]]:
        system_content = self._prepare_system_prompt(user_memories)
        messages: list[dict[str, str]] = [
            {"role": MessageRole.system.value, "content": system_content}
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

    def _build_messages_multimodal(
        self,
        conversation: Conversation,
        user_message: str,
        user_memories: list[dict[str, Any]] | None = None,
        web_search_enabled: bool = False,
    ) -> list[dict]:
        system_content = self._prepare_system_prompt(user_memories)
        messages = [
            {"role": "system", "content": system_content}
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

    def _prepare_system_prompt(self, user_memories: list[dict[str, Any]] | None = None) -> str:
        prompt = self.system_prompt
        if user_memories:
            facts = [str(m.get("fact")) for m in user_memories if m.get("fact")]
            if facts:
                memory_block = "\n".join(f"- {f}" for f in facts)
                prompt += f"\n\n[USER MEMORY & PREFERENCES]\nRemember the following facts about this user across sessions:\n{memory_block}"
        return prompt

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




