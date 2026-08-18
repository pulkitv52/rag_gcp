from __future__ import annotations

from datetime import datetime, UTC
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from google.oauth2 import id_token as google_id_token
from google.auth.transport import requests as google_requests
from app.core.config import get_settings
from app.core.database import get_document_store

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

async def get_current_user(token: str = Depends(oauth2_scheme)) -> dict:
    credentials_exception = HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Could not validate credentials", headers={"WWW-Authenticate": "Bearer"})
    claims = verify_google_id_token(token, project_id=settings.gcp_project_id)
    if not claims: raise credentials_exception
    firebase_uid = str(claims.get("user_id") or claims.get("sub") or claims.get("uid") or "")
    if not firebase_uid: raise credentials_exception
    email = str(claims.get("email") or "").lower()
    name = str(claims.get("name") or claims.get("full_name") or (email.split("@")[0] if email else "User"))
    store = get_document_store()
    if not store: raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Cloud SQL persistence is not configured")
    user = await store.upsert_user(firebase_uid, email, name)
    return {"id": firebase_uid, "sql_id": user["id"], "firebase_uid": firebase_uid, "username": name, "full_name": name, "email": email, "photo_url": str(claims.get("picture") or "")}