from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any
import litellm
from app.core.logger import logger

EXTRACTION_SYSTEM_PROMPT = """You are a Memory Extraction Engine for an AI Assistant.
Analyze the user message and assistant reply to extract any NEW, DURABLE personal facts, technical stack details, project requirements, or explicit preferences expressed by the user.

Rules:
1. Extract ONLY facts that will be useful across future turns (e.g. "User works on GCP Cloud Run with FastAPI", "User prefers concise code with Python typing").
2. DO NOT extract temporary questions or standard conversation pleasantries.
3. Return a JSON object with key "memories" containing a list of objects with "fact" and "category" ("tech_stack", "user_preference", "background", or "project_goal").
4. If no durable facts are present, return {"memories": []}.

JSON Schema Output Format:
{
  "memories": [
    {"fact": "...", "category": "..."}
  ]
}
"""

async def extract_user_memories(user_message: str, assistant_reply: str, gemini_api_key: str | None) -> list[dict[str, str]]:
    """Runs a background pass to detect new durable user facts from a conversation turn."""
    if not gemini_api_key or not user_message.strip():
        return []

    prompt = f"User Message: {user_message}\nAssistant Reply: {assistant_reply[:500]}"
    fallback_models = ["vertex_ai/gemini-3.5-flash"]

    for model_name in fallback_models:
        try:
            response = await litellm.acompletion(
                model=model_name,
                messages=[
                    {"role": "system", "content": EXTRACTION_SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
                api_key=gemini_api_key,
            )
            content = response.choices[0].message.content.strip()
            if content.startswith("```"):
                content = content.split("\n", 1)[-1].rsplit("```", 1)[0].strip()

            data = json.loads(content)
            memories = data.get("memories") or []
            logger.info(f"[Memory Service] Extracted {len(memories)} new memories using model {model_name}.")
            return memories
        except Exception as exc:
            logger.warning(f"[Memory Service] Extraction attempt with model {model_name} failed: {exc}")

    return []

async def save_user_memory(db: Any, user_id: str, fact_dict: dict[str, str]) -> dict[str, Any]:
    """Writes a durable user memory to Cloud SQL."""
    fact = str(fact_dict.get("fact") or "").strip()
    category = str(fact_dict.get("category") or "user_preference").strip()
    if not fact:
        return {}
    try:
        saved = await db.save_user_memory(user_id, fact, category)
        logger.info("[Memory Service] Saved Cloud SQL memory %s for user %s", saved["id"], user_id)
        return saved
    except Exception as exc:
        logger.error("[Memory Service] Error saving Cloud SQL memory: %s", exc)
        return {}


async def get_user_memories(db: Any, user_id: str) -> list[dict[str, Any]]:
    """Retrieves durable user memories from Cloud SQL."""
    try:
        return await db.list_user_memories(user_id)
    except Exception as exc:
        logger.error("[Memory Service] Error fetching Cloud SQL memories for user %s: %s", user_id, exc)
        return []


async def delete_user_memory(db: Any, user_id: str, memory_id: str) -> bool:
    """Deletes one Cloud SQL memory owned by the authenticated user."""
    try:
        return await db.delete_user_memory(user_id, memory_id)
    except Exception as exc:
        logger.error("[Memory Service] Error deleting Cloud SQL memory %s: %s", memory_id, exc)
        return False