from __future__ import annotations

from google.cloud import firestore
from app.core.config import get_settings

_client: firestore.AsyncClient | None = None


def get_firestore_client() -> firestore.AsyncClient:
    """Return a singleton AsyncClient for Google Cloud Firestore."""
    global _client
    if _client is None:
        settings = get_settings()
        _client = firestore.AsyncClient(
            project=settings.gcp_project_id or None,
            database=settings.firestore_database_id,
        )
    return _client


