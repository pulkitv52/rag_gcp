from __future__ import annotations

import asyncio
import hashlib
import re
import uuid
from typing import Any

from google.cloud import aiplatform

from app.core.database import CloudSqlDocumentStore
from app.core.logger import logger


class DocumentRagError(RuntimeError):
    pass


def chunk_text(text: str, size: int, overlap: int) -> list[str]:
    if size <= 0 or overlap < 0 or overlap >= size:
        raise ValueError("invalid RAG chunk configuration")
    clean = re.sub(r"[ \t]+", " ", text).strip()
    chunks: list[str] = []
    start = 0
    while start < len(clean):
        end = min(len(clean), start + size)
        if end < len(clean):
            boundary = clean.rfind(" ", start + size // 2, end)
            if boundary > start:
                end = boundary
        value = clean[start:end].strip()
        if value:
            chunks.append(value)
        if end == len(clean):
            break
        start = end - overlap
    return chunks


class DocumentRagService:
    def __init__(self, store: CloudSqlDocumentStore | None, settings: Any) -> None:
        self.store = store
        self.settings = settings
        aiplatform.init(project=settings.gcp_project_id, location="us-central1")

    def _store(self) -> CloudSqlDocumentStore:
        if not self.store:
            raise DocumentRagError("Document RAG is not configured. Set up Cloud SQL and try again.")
        return self.store

    async def _embed(self, texts: list[str], task: str) -> list[list[float]]:
        return await asyncio.to_thread(self._embed_sync, texts, task)

    def _embed_sync(self, texts: list[str], task: str) -> list[list[float]]:
        from vertexai.language_models import TextEmbeddingInput, TextEmbeddingModel
        model = TextEmbeddingModel.from_pretrained(self.settings.rag_embedding_model)
        values = model.get_embeddings([TextEmbeddingInput(text, task) for text in texts], output_dimensionality=self.settings.rag_embedding_dimensions)
        return [list(value.values) for value in values]

    async def index(self, user_id: str, conversation_id: str, file_name: str, text: str) -> dict[str, Any]:
        chunks = chunk_text(text, self.settings.rag_chunk_size, self.settings.rag_chunk_overlap)
        if not chunks:
            raise DocumentRagError("No readable text was found in the attached document.")
        try:
            checksum = hashlib.sha256(text.encode()).hexdigest()
            existing = await self._store().find_document(user_id, conversation_id, checksum)
            if existing:
                return {**existing, "reused": True}
            embeddings = await self._embed(chunks, "RETRIEVAL_DOCUMENT")
            document_id = str(uuid.uuid4())
            await self._store().save(document_id, user_id, conversation_id, file_name, checksum, None, chunks, embeddings)
            return {"id": document_id, "file_name": file_name, "chunk_count": len(chunks), "reused": False}
        except Exception as exc:
            logger.exception("Document RAG indexing failed")
            raise DocumentRagError("Unable to index this document. Verify the Cloud SQL RAG schema is initialized.") from exc

    async def context(self, user_id: str, conversation_id: str, question: str) -> tuple[str, list[dict[str, Any]]]:
        try:
            query = (await self._embed([question], "RETRIEVAL_QUERY"))[0]
            rows = await self._store().search(user_id, conversation_id, query, self.settings.rag_retrieval_limit)
        except DocumentRagError:
            raise
        except Exception as exc:
            logger.exception("Document RAG retrieval failed")
            raise DocumentRagError("Document RAG is temporarily unavailable. Please try again.") from exc
        remaining = self.settings.rag_context_max_characters
        sections: list[str] = []
        citations: list[dict[str, Any]] = []
        for row in rows:
            content = row["content"][:remaining].strip()
            if not content:
                continue
            source = f'{row["file_name"]}#chunk-{row["chunk_index"] + 1}'
            sections.append(f"[Source: {source}]\n{content}")
            citations.append({"kind": "document", "document_id": row["document_id"], "file_name": row["file_name"], "chunk_index": row["chunk_index"], "label": source, "excerpt": content})
            remaining -= len(content)
            if remaining <= 0:
                break
        if not sections:
            return "", []
        return "[Retrieved document context]\nUse only these sources for document-specific claims. Cite [filename#chunk-N]; say when the sources do not support the answer.\n\n" + "\n\n".join(sections), citations