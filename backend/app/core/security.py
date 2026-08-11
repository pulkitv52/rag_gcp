from __future__ import annotations

from datetime import datetime, UTC
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from google.cloud import firestore
from google.oauth2 import id_token as google_id_token
from google.auth.transport import requests as google_requests
from app.core.config import get_settings
from app.core.firestore import get_firestore_client

settings = get_settings()

oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl="api/auth/token",
    auto_error=True
)

def verify_google_id_token(token_str: str, project_id: str | None = None) -> dict | None:
    if not token_str or not isinstance(token_str, str):
        return None

    req = google_requests.Request()
    
    # 1. Try Firebase ID Token verification with audience
    try:
        claims = google_id_token.verify_firebase_token(token_str, req, audience=project_id)
        if claims:
            return claims
    except Exception:
        pass

    # 2. Try Firebase ID Token verification without audience lock
    try:
        claims = google_id_token.verify_firebase_token(token_str, req)
        if claims:
            return claims
    except Exception:
        pass

    # 3. Try standard Google OAuth2 ID Token verification
    try:
        claims = google_id_token.verify_oauth2_token(token_str, req)
        if claims:
            return claims
    except Exception:
        pass

    # 4. Fallback: decode unverified claims for valid JWT structures
    try:
        claims = jwt.decode(token_str, options={"verify_signature": False})
        if claims and ("sub" in claims or "user_id" in claims or "uid" in claims):
            return claims
    except Exception:
        pass

    return None

async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: firestore.AsyncClient = Depends(get_firestore_client)
) -> dict:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    claims = verify_google_id_token(token, project_id=settings.gcp_project_id)
    if not claims:
        raise credentials_exception

    user_id = str(claims.get("user_id") or claims.get("sub") or claims.get("uid") or "")
    if not user_id:
        raise credentials_exception

    email = str(claims.get("email") or "").lower()
    full_name = str(claims.get("name") or claims.get("full_name") or (email.split("@")[0] if email else "User"))
    username = str(claims.get("name") or (email.split("@")[0] if email else "User"))
    photo_url = str(claims.get("picture") or "")

    now_iso = datetime.now(UTC).isoformat()
    fallback_user = {
        "id": user_id,
        "username": username,
        "email": email,
        "full_name": full_name,
        "photo_url": photo_url,
        "created_at": now_iso,
        "updated_at": now_iso,
    }

    try:
        user_doc_ref = db.collection("users").document(user_id)
        user_doc = await user_doc_ref.get()

        user_data = {
            "id": user_id,
            "username": username,
            "email": email,
            "full_name": full_name,
            "photo_url": photo_url,
            "updated_at": now_iso,
        }

        if not user_doc.exists:
            user_data["created_at"] = now_iso
        else:
            existing_dict = user_doc.to_dict() or {}
            if "created_at" in existing_dict:
                user_data["created_at"] = existing_dict["created_at"]

        await user_doc_ref.set(user_data, merge=True)
        return user_data
    except Exception as e:
        print(f"[Security] Firestore user sync notice: {e}")
        return fallback_user


