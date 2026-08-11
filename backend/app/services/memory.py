from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any
import litellm
from google.cloud import firestore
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

async def save_user_memory(db: firestore.AsyncClient, user_id: str, fact_dict: dict[str, str]) -> dict[str, Any]:
    """Writes a new memory fact to Firestore user_memory collection."""
    fact = str(fact_dict.get("fact") or "").strip()
    category = str(fact_dict.get("category") or "user_preference").strip()
    if not fact:
        return {}

    mem_id = f"mem_{uuid.uuid4().hex[:12]}"
    now = datetime.now(timezone.utc).isoformat()
    doc_data = {
        "id": mem_id,
        "user_id": user_id,
        "fact": fact,
        "category": category,
        "created_at": now,
        "updated_at": now,
    }

    try:
        doc_ref = db.collection("user_memory").document(mem_id)
        await doc_ref.set(doc_data, merge=True)
        logger.info(f"[Memory Service] Saved memory {mem_id} for user {user_id}: '{fact}'")
        return doc_data
    except Exception as exc:
        logger.error(f"[Memory Service] Error saving memory: {exc}")
        return doc_data

async def get_user_memories(db: firestore.AsyncClient, user_id: str) -> list[dict[str, Any]]:
    """Retrieves all active memory documents for a given user."""
    try:
        query = db.collection("user_memory").where("user_id", "==", user_id)
        docs = await query.get()
        memories = [doc.to_dict() for doc in docs if doc.exists]
        memories.sort(key=lambda x: x.get("created_at", ""), reverse=True)
        return memories
    except Exception as exc:
        logger.error(f"[Memory Service] Error fetching memories for user {user_id}: {exc}")
        return []

async def delete_user_memory(db: firestore.AsyncClient, user_id: str, memory_id: str) -> bool:
    """Deletes a specific user memory document from Firestore."""
    try:
        doc_ref = db.collection("user_memory").document(memory_id)
        doc = await doc_ref.get()
        if doc.exists and doc.to_dict().get("user_id") == user_id:
            await doc_ref.delete()
            logger.info(f"[Memory Service] Deleted memory {memory_id} for user {user_id}")
            return True
        return False
    except Exception as exc:
        logger.error(f"[Memory Service] Error deleting memory {memory_id}: {exc}")
        return False



