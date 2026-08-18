from __future__ import annotations

from typing import Any
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.core.security import get_current_user
from app.core.database import get_document_store
from app.services.memory import delete_user_memory, get_user_memories, save_user_memory

router = APIRouter(prefix="/memory", tags=["memory"])

class CreateMemoryRequest(BaseModel):
    fact: str = Field(..., min_length=1, description="The memory fact to save")
    category: str = Field("user_preference", description="Category of the memory")

@router.get("", response_model=list[dict[str, Any]])
async def list_memories(
    current_user: dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_document_store),
) -> list[dict[str, Any]]:
    """List all long-term memories for the authenticated user."""
    user_id = str(current_user.get("sql_id") or current_user["id"])
    if db is None: raise HTTPException(status_code=503, detail="Cloud SQL persistence is not configured")
    return await get_user_memories(db, user_id)

@router.post("", response_model=dict[str, Any], status_code=status.HTTP_201_CREATED)
async def create_memory(
    request: CreateMemoryRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_document_store),
) -> dict[str, Any]:
    """Manually add a preference or memory fact for the user."""
    user_id = str(current_user.get("sql_id") or current_user["id"])
    if db is None: raise HTTPException(status_code=503, detail="Cloud SQL persistence is not configured")
    saved = await save_user_memory(db, user_id, {"fact": request.fact, "category": request.category})
    if not saved:
        raise HTTPException(status_code=400, detail="Failed to save memory fact")
    return saved

@router.delete("/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_memory(
    memory_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_document_store),
) -> None:
    """Delete a specific memory by ID."""
    user_id = str(current_user.get("sql_id") or current_user["id"])
    if db is None: raise HTTPException(status_code=503, detail="Cloud SQL persistence is not configured")
    deleted = await delete_user_memory(db, user_id, memory_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Memory document not found")


