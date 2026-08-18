from __future__ import annotations

import asyncio
import json

from typing import TYPE_CHECKING, Any

import asyncpg
from google.cloud.sql.connector import Connector

if TYPE_CHECKING:
    from app.core.config import Settings


class CloudSqlDocumentStore:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.pool: asyncpg.Pool | None = None
        self.connector: Connector | None = None

    async def connect(self) -> None:
        if self.settings.database_url:
            dsn = self.settings.database_url.replace("postgresql+asyncpg://", "postgresql://")
            self.pool = await asyncpg.create_pool(dsn=dsn, min_size=1, max_size=5)
        elif self.settings.cloud_sql_instance_connection_name and self.settings.cloud_sql_database_user and self.settings.cloud_sql_database_password:
            self.connector = Connector(loop=asyncio.get_running_loop())
            async def connection(*_: Any, **__: Any) -> asyncpg.Connection:
                return await self.connector.connect_async(self.settings.cloud_sql_instance_connection_name, "asyncpg", user=self.settings.cloud_sql_database_user, password=self.settings.cloud_sql_database_password, db=self.settings.cloud_sql_database_name)
            self.pool = await asyncpg.create_pool(connect=connection, min_size=1, max_size=5)
        else:
            raise RuntimeError("Cloud SQL configuration is missing")
        async with self._pool().acquire() as conn:
            await conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
            await conn.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")
            await conn.execute("""CREATE TABLE IF NOT EXISTS app_users (
                id UUID PRIMARY KEY, firebase_uid TEXT UNIQUE NOT NULL, email TEXT, display_name TEXT,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now(), updated_at TIMESTAMPTZ NOT NULL DEFAULT now())""")
            await conn.execute("""CREATE TABLE IF NOT EXISTS conversations_sql (
                id UUID PRIMARY KEY, user_id UUID NOT NULL REFERENCES app_users(id) ON DELETE CASCADE,
                title TEXT NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now(), updated_at TIMESTAMPTZ NOT NULL DEFAULT now())""")
            await conn.execute("""CREATE TABLE IF NOT EXISTS messages_sql (
                id UUID PRIMARY KEY, conversation_id UUID NOT NULL REFERENCES conversations_sql(id) ON DELETE CASCADE,
                role TEXT NOT NULL CHECK(role IN ('user','assistant','system')), content TEXT NOT NULL,
                image_base64 TEXT, dashboard_artifact JSONB, citations JSONB NOT NULL DEFAULT '[]'::jsonb,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now())""")
            await conn.execute("""CREATE TABLE IF NOT EXISTS attachments (
                id UUID PRIMARY KEY, conversation_id UUID NOT NULL REFERENCES conversations_sql(id) ON DELETE CASCADE,
                user_id UUID NOT NULL REFERENCES app_users(id) ON DELETE CASCADE, original_name TEXT NOT NULL,
                content_type TEXT NOT NULL, size_bytes BIGINT NOT NULL CHECK(size_bytes <= 20971520), sha256 TEXT NOT NULL,
                content BYTEA NOT NULL, preview_text TEXT, upload_status TEXT NOT NULL DEFAULT 'uploaded', error_message TEXT,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now())""")
            await conn.execute("""CREATE TABLE IF NOT EXISTS user_memories_sql (
                id UUID PRIMARY KEY, user_id UUID NOT NULL REFERENCES app_users(id) ON DELETE CASCADE,
                fact TEXT NOT NULL, category TEXT NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now(), updated_at TIMESTAMPTZ NOT NULL DEFAULT now())""")
            await conn.execute("""CREATE TABLE IF NOT EXISTS agent_runs (
                id UUID PRIMARY KEY, conversation_id UUID NOT NULL REFERENCES conversations_sql(id) ON DELETE CASCADE,
                user_id UUID NOT NULL REFERENCES app_users(id) ON DELETE CASCADE, status TEXT NOT NULL,
                plan JSONB, events JSONB NOT NULL DEFAULT '[]'::jsonb, started_at TIMESTAMPTZ, completed_at TIMESTAMPTZ)""")
            await conn.execute("""CREATE TABLE IF NOT EXISTS analysis_workspaces (
                id UUID PRIMARY KEY, conversation_id UUID NOT NULL REFERENCES conversations_sql(id) ON DELETE CASCADE,
                agent_run_id UUID REFERENCES agent_runs(id) ON DELETE CASCADE, title TEXT NOT NULL, summary TEXT,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now(), updated_at TIMESTAMPTZ NOT NULL DEFAULT now())""")
            await conn.execute("""CREATE TABLE IF NOT EXISTS workspace_artifacts (
                id UUID PRIMARY KEY, workspace_id UUID NOT NULL REFERENCES analysis_workspaces(id) ON DELETE CASCADE,
                conversation_id UUID NOT NULL REFERENCES conversations_sql(id) ON DELETE CASCADE, kind TEXT NOT NULL,
                title TEXT NOT NULL, content JSONB, binary_content BYTEA, mime_type TEXT, created_at TIMESTAMPTZ NOT NULL DEFAULT now())""")
            await conn.execute("CREATE INDEX IF NOT EXISTS conversations_sql_user_updated_idx ON conversations_sql(user_id, updated_at DESC)")
            await conn.execute("CREATE INDEX IF NOT EXISTS messages_sql_conversation_created_idx ON messages_sql(conversation_id, created_at)")
            await conn.execute("CREATE INDEX IF NOT EXISTS attachments_conversation_created_idx ON attachments(conversation_id, created_at DESC)")
            await conn.execute("CREATE TABLE IF NOT EXISTS rag_documents (id UUID PRIMARY KEY, conversation_id UUID REFERENCES conversations_sql(id) ON DELETE CASCADE, user_id TEXT NOT NULL, file_name TEXT NOT NULL, checksum TEXT NOT NULL, storage_object TEXT, chunk_count INTEGER NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now(), UNIQUE(user_id, conversation_id, checksum))")
            await conn.execute(f"CREATE TABLE IF NOT EXISTS rag_document_chunks (id UUID PRIMARY KEY, document_id UUID NOT NULL REFERENCES rag_documents(id) ON DELETE CASCADE, user_id TEXT NOT NULL, chunk_index INTEGER NOT NULL, content TEXT NOT NULL, embedding vector({self.settings.rag_embedding_dimensions}) NOT NULL, UNIQUE(document_id, chunk_index))")
            await conn.execute("ALTER TABLE rag_documents ADD COLUMN IF NOT EXISTS storage_object TEXT")
            await conn.execute("ALTER TABLE rag_documents ADD COLUMN IF NOT EXISTS conversation_id UUID")
            await conn.execute("ALTER TABLE rag_documents DROP CONSTRAINT IF EXISTS rag_documents_user_id_checksum_key")
            await conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS rag_documents_user_conversation_checksum_idx ON rag_documents(user_id, conversation_id, checksum)")
            await conn.execute("""DO $$ BEGIN ALTER TABLE rag_documents ADD CONSTRAINT rag_documents_conversation_fk FOREIGN KEY (conversation_id) REFERENCES conversations_sql(id) ON DELETE CASCADE; EXCEPTION WHEN duplicate_object THEN NULL; END $$""")
            await conn.execute("CREATE INDEX IF NOT EXISTS rag_chunks_user_id_idx ON rag_document_chunks(user_id)")

    async def close(self) -> None:
        if self.pool:
            await self.pool.close()
        if self.connector:
            await self.connector.close_async()

    async def store_attachment(self, conversation_id: str, user_id: str, name: str, content_type: str, content: bytes, checksum: str, preview_text: str | None = None) -> dict[str, Any]:
        existing = await self._pool().fetchrow("SELECT id::text,original_name,content_type,size_bytes,upload_status,created_at FROM attachments WHERE conversation_id=$1 AND sha256=$2 ORDER BY created_at LIMIT 1", conversation_id, checksum)
        if existing:
            return dict(existing)
        row = await self._pool().fetchrow("INSERT INTO attachments(id,conversation_id,user_id,original_name,content_type,size_bytes,sha256,content,preview_text,upload_status) VALUES(gen_random_uuid(),$1,$2,$3,$4,$5,$6,$7,$8,'ready') RETURNING id::text,original_name,content_type,size_bytes,upload_status,created_at", conversation_id,user_id,name,content_type,len(content),checksum,content,preview_text)
        return dict(row)

    async def list_attachments(self, conversation_id: str, user_id: str) -> list[dict[str, Any]]:
        rows = await self._pool().fetch("SELECT DISTINCT ON (sha256) id::text,original_name,content_type,size_bytes,upload_status,created_at FROM attachments WHERE conversation_id=$1 AND user_id=$2 ORDER BY sha256, created_at DESC", conversation_id,user_id)
        return [dict(row) for row in rows]

    async def list_user_attachments(self, user_id: str) -> list[dict[str, Any]]:
        rows = await self._pool().fetch("SELECT DISTINCT ON (sha256) id::text,conversation_id::text,original_name,content_type,size_bytes,upload_status,created_at FROM attachments WHERE user_id=$1 ORDER BY sha256, created_at DESC", user_id)
        return sorted((dict(row) for row in rows), key=lambda item: item["created_at"], reverse=True)

    async def get_attachment(self, attachment_id: str, user_id: str) -> dict[str, Any] | None:
        row = await self._pool().fetchrow("SELECT id::text,conversation_id::text,original_name,content_type,size_bytes,content,preview_text FROM attachments WHERE id=$1 AND user_id=$2", attachment_id,user_id)
        return dict(row) if row else None
    async def save_user_memory(self, user_id: str, fact: str, category: str) -> dict[str, Any]:
        row = await self._pool().fetchrow(
            "INSERT INTO user_memories_sql(id,user_id,fact,category) VALUES(gen_random_uuid(),$1,$2,$3) RETURNING id::text,user_id::text,fact,category,created_at,updated_at",
            user_id, fact, category,
        )
        return dict(row)

    async def list_user_memories(self, user_id: str) -> list[dict[str, Any]]:
        rows = await self._pool().fetch(
            "SELECT id::text,user_id::text,fact,category,created_at,updated_at FROM user_memories_sql WHERE user_id=$1 ORDER BY updated_at DESC",
            user_id,
        )
        return [dict(row) for row in rows]

    async def delete_user_memory(self, user_id: str, memory_id: str) -> bool:
        result = await self._pool().execute("DELETE FROM user_memories_sql WHERE id=$1 AND user_id=$2", memory_id, user_id)
        return result.endswith("1")

    async def upsert_user(self, firebase_uid: str, email: str, display_name: str) -> dict[str, Any]:
        row = await self._pool().fetchrow("""INSERT INTO app_users(id, firebase_uid, email, display_name)
            VALUES(gen_random_uuid(), $1, $2, $3) ON CONFLICT(firebase_uid) DO UPDATE
            SET email=EXCLUDED.email, display_name=EXCLUDED.display_name, updated_at=now()
            RETURNING id::text, firebase_uid, email, display_name""", firebase_uid, email, display_name)
        return dict(row)

    async def create_or_get_conversation(self, conversation_id: str | None, user_id: str, title: str) -> dict[str, Any]:
        if conversation_id:
            row = await self._pool().fetchrow("SELECT id::text, user_id::text, title, created_at, updated_at FROM conversations_sql WHERE id=$1 AND user_id=$2", conversation_id, user_id)
            if row: return dict(row)
        row = await self._pool().fetchrow("INSERT INTO conversations_sql(id,user_id,title) VALUES(gen_random_uuid(),$1,$2) RETURNING id::text,user_id::text,title,created_at,updated_at", user_id, title)
        return dict(row)

    async def append_conversation_message(self, conversation_id: str, role: str, content: str, image_base64: str | None = None, artifact: dict[str, Any] | None = None, citations: list[dict[str, Any]] | None = None) -> None:
        await self._pool().execute("INSERT INTO messages_sql(id,conversation_id,role,content,image_base64,dashboard_artifact,citations) VALUES(gen_random_uuid(),$1,$2,$3,$4,$5::jsonb,$6::jsonb)", conversation_id, role, content, image_base64, json.dumps(artifact) if artifact else None, json.dumps(citations or []))
        if artifact:
            await self.record_dashboard_artifact(conversation_id, artifact)
        await self._pool().execute("UPDATE conversations_sql SET updated_at=now(), title=CASE WHEN title='New conversation' AND $2='user' THEN $3 ELSE title END WHERE id=$1", conversation_id, role, content[:48])

    async def record_dashboard_artifact(self, conversation_id: str, artifact: dict[str, Any]) -> None:
        """Persist a completed data-science dashboard in its conversation workspace."""
        artifact_content = artifact.get("content")
        try:
            artifact_payload = json.loads(artifact_content) if isinstance(artifact_content, str) else artifact_content
        except json.JSONDecodeError:
            artifact_payload = {"raw": artifact_content}
        async with self._pool().acquire() as conn, conn.transaction():
            user_id = await conn.fetchval("SELECT user_id FROM conversations_sql WHERE id=$1", conversation_id)
            if user_id is None:
                raise RuntimeError("Cannot save a workspace artifact for a missing conversation")
            run_id = await conn.fetchval(
                "INSERT INTO agent_runs(id,conversation_id,user_id,status,events,started_at,completed_at) VALUES(gen_random_uuid(),$1,$2,'completed',$3::jsonb,now(),now()) RETURNING id",
                conversation_id, user_id, json.dumps([{"type": "dashboard", "artifact_id": artifact.get("id")}]),
            )
            workspace_id = await conn.fetchval(
                "INSERT INTO analysis_workspaces(id,conversation_id,agent_run_id,title,summary) VALUES(gen_random_uuid(),$1,$2,'Analysis workspace',$3) RETURNING id",
                conversation_id, run_id, artifact.get("title", "Analysis workspace"),
            )
            await conn.execute(
                "INSERT INTO workspace_artifacts(id,workspace_id,conversation_id,kind,title,content,mime_type) VALUES(gen_random_uuid(),$1,$2,'dashboard',$3,$4::jsonb,'application/json')",
                workspace_id, conversation_id, artifact.get("title", "Data Science Report & Dashboard"), json.dumps(artifact_payload),
            )
    async def get_conversation(self, conversation_id: str, user_id: str) -> dict[str, Any] | None:
        conv = await self._pool().fetchrow("SELECT id::text,user_id::text,title,created_at,updated_at FROM conversations_sql WHERE id=$1 AND user_id=$2", conversation_id, user_id)
        if not conv: return None
        rows = await self._pool().fetch("SELECT role,content,image_base64,dashboard_artifact,citations,created_at FROM messages_sql WHERE conversation_id=$1 ORDER BY created_at", conversation_id)
        messages: list[dict[str, Any]] = []
        for row in rows:
            message = dict(row)
            for field, fallback in (("dashboard_artifact", None), ("citations", [])):
                value = message.get(field)
                if isinstance(value, str):
                    try:
                        message[field] = json.loads(value)
                    except json.JSONDecodeError:
                        message[field] = fallback
            messages.append(message)
        data = dict(conv)
        data["messages"] = messages
        return data

    async def list_conversations_sql(self, user_id: str) -> list[dict[str, Any]]:
        rows = await self._pool().fetch("SELECT c.id::text,c.user_id::text,c.title,c.created_at,c.updated_at,COUNT(m.id)::int message_count FROM conversations_sql c LEFT JOIN messages_sql m ON m.conversation_id=c.id WHERE c.user_id=$1 GROUP BY c.id ORDER BY c.updated_at DESC", user_id)
        return [dict(row) for row in rows]

    async def delete_conversation_sql(self, conversation_id: str, user_id: str) -> bool:
        result = await self._pool().execute("DELETE FROM conversations_sql WHERE id=$1 AND user_id=$2", conversation_id, user_id)
        return result.endswith("1")
    async def find_document(self, user_id: str, conversation_id: str, checksum: str) -> dict[str, Any] | None:
        row = await self._pool().fetchrow("SELECT id::text, file_name, chunk_count, storage_object FROM rag_documents WHERE user_id=$1 AND conversation_id=$2 AND checksum=$3", user_id, conversation_id, checksum)
        return dict(row) if row else None

    async def save(self, document_id: str, user_id: str, conversation_id: str, file_name: str, checksum: str, storage_object: str | None, chunks: list[str], embeddings: list[list[float]]) -> None:
        async with self._pool().acquire() as conn, conn.transaction():
            await conn.execute("INSERT INTO rag_documents(id,conversation_id,user_id,file_name,checksum,storage_object,chunk_count) VALUES($1,$2,$3,$4,$5,$6,$7)", document_id, conversation_id, user_id, file_name, checksum, storage_object, len(chunks))
            await conn.executemany("INSERT INTO rag_document_chunks(id,document_id,user_id,chunk_index,content,embedding) VALUES($1,$2,$3,$4,$5,$6::vector)", [(str(__import__('uuid').uuid4()), document_id, user_id, i, text, str(vector)) for i, (text, vector) in enumerate(zip(chunks, embeddings, strict=True))])

    async def list_documents(self, user_id: str, conversation_id: str) -> list[dict[str, Any]]:
        rows = await self._pool().fetch("SELECT id::text, file_name, chunk_count, created_at, storage_object FROM rag_documents WHERE user_id=$1 AND conversation_id=$2 ORDER BY created_at DESC", user_id, conversation_id)
        return [dict(row) for row in rows]

    async def search(self, user_id: str, conversation_id: str, embedding: list[float], limit: int) -> list[dict[str, Any]]:
        rows = await self._pool().fetch("SELECT c.document_id::text,d.file_name,c.chunk_index,c.content,(c.embedding <=> $3::vector) distance FROM rag_document_chunks c JOIN rag_documents d ON d.id=c.document_id WHERE c.user_id=$1 AND d.conversation_id=$2 ORDER BY c.embedding <=> $3::vector LIMIT $4", user_id, conversation_id, str(embedding), limit)
        return [dict(row) for row in rows]

    def _pool(self) -> asyncpg.Pool:
        if not self.pool:
            raise RuntimeError("Cloud SQL pool is not connected")
        return self.pool


_store: CloudSqlDocumentStore | None = None

async def initialize_document_store(settings: Settings) -> None:
    global _store
    if not (settings.database_url or settings.cloud_sql_instance_connection_name):
        return
    _store = CloudSqlDocumentStore(settings)
    await _store.connect()

def get_document_store() -> CloudSqlDocumentStore | None:
    return _store

async def close_document_store() -> None:
    global _store
    if _store:
        await _store.close()
        _store = None