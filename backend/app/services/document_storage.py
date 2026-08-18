from __future__ import annotations

import asyncio
from google.cloud import storage

from app.core.config import Settings


class DocumentStorage:
    def __init__(self, settings: Settings) -> None:
        if not settings.document_storage_bucket:
            raise RuntimeError("Document storage is not configured")
        self.bucket_name = settings.document_storage_bucket
        self.client = storage.Client(project=settings.gcp_project_id)

    async def upload(self, user_id: str, document_id: str, file_name: str, content: bytes) -> str:
        object_name = f"documents/{user_id}/{document_id}/{file_name}"
        await asyncio.to_thread(self._upload, object_name, content)
        return object_name

    def _upload(self, object_name: str, content: bytes) -> None:
        blob = self.client.bucket(self.bucket_name).blob(object_name)
        blob.upload_from_string(content, content_type="application/octet-stream")

    async def download(self, object_name: str) -> bytes:
        return await asyncio.to_thread(self.client.bucket(self.bucket_name).blob(object_name).download_as_bytes)