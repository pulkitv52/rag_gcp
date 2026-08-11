from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from app.core.security import get_current_user

router = APIRouter(prefix="/auth", tags=["auth"])

class UserAuthResponse(BaseModel):
    id: str
    username: str
    email: str
    full_name: str
    photo_url: str | None = None

@router.get("/me", response_model=UserAuthResponse)
async def get_me(current_user: dict = Depends(get_current_user)) -> UserAuthResponse:
    return UserAuthResponse(
        id=str(current_user["id"]),
        username=str(current_user.get("username") or "User"),
        email=str(current_user.get("email") or ""),
        full_name=str(current_user.get("full_name") or "Google User"),
        photo_url=current_user.get("photo_url"),
    )


