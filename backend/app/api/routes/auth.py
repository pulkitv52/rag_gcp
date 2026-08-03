from __future__ import annotations

import uuid
from datetime import datetime, UTC
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel
from google.cloud import firestore
from app.core.firestore import get_firestore_client
from app.core.security import hash_password, verify_password, create_access_token, get_current_user

router = APIRouter(prefix="/auth", tags=["auth"])

class UserRegisterRequest(BaseModel):
    username: str
    email: str
    full_name: str
    password: str

class UserAuthResponse(BaseModel):
    id: str
    username: str
    email: str
    full_name: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str

@router.post("/register", response_model=UserAuthResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: UserRegisterRequest,
    db: firestore.AsyncClient = Depends(get_firestore_client)
) -> UserAuthResponse:
    username_clean = payload.username.strip()
    email_clean = payload.email.strip().lower()
    full_name_clean = payload.full_name.strip()

    if not username_clean:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username cannot be empty"
        )
    if not email_clean or "@" not in email_clean:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A valid email address is required"
        )
    if not full_name_clean:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Full name cannot be empty"
        )

    # Check if username or email already registered
    existing_username = await db.collection("users").where(
        filter=firestore.FieldFilter("username", "==", username_clean)
    ).limit(1).get()
    if existing_username:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username already registered"
        )

    existing_email = await db.collection("users").where(
        filter=firestore.FieldFilter("email", "==", email_clean)
    ).limit(1).get()
    if existing_email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered"
        )

    user_id = str(uuid.uuid4())
    user_data = {
        "id": user_id,
        "username": username_clean,
        "email": email_clean,
        "full_name": full_name_clean,
        "hashed_password": hash_password(payload.password),
        "created_at": datetime.now(UTC).isoformat(),
    }
    await db.collection("users").document(user_id).set(user_data)

    return UserAuthResponse(
        id=user_id,
        username=username_clean,
        email=email_clean,
        full_name=full_name_clean,
    )

@router.post("/token", response_model=TokenResponse)
async def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: firestore.AsyncClient = Depends(get_firestore_client)
) -> TokenResponse:
    username_clean = form_data.username.strip()
    results = await db.collection("users").where(
        filter=firestore.FieldFilter("username", "==", username_clean)
    ).limit(1).get()

    if not results:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_data = results[0].to_dict()
    if not verify_password(form_data.password, user_data.get("hashed_password", "")):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token = create_access_token(data={"sub": user_data["id"]})
    return TokenResponse(access_token=access_token, token_type="bearer")

@router.get("/me", response_model=UserAuthResponse)
async def get_me(current_user: dict = Depends(get_current_user)) -> UserAuthResponse:
    return UserAuthResponse(
        id=str(current_user["id"]),
        username=current_user["username"],
        email=current_user["email"],
        full_name=current_user["full_name"],
    )
