# Cloud SQL Conversation Workspace Plan

## Goal

Make Cloud SQL PostgreSQL the single source of truth for every persistent Atlas
workspace item. A user must be able to return at any time, open a prior
conversation, and see:

- the full chat history;
- every uploaded PDF, DOCX, CSV, XLS/XLSX, image, and other attachment;
- preview and download controls for each owned file;
- document-RAG status, chunks, and citations;
- every agent run, analysis workspace, dashboard, chart, report, generated
  script, and generated output file.

Firebase Auth remains only an identity provider. Firestore is not used at
runtime after migration.

## Non-Negotiable Ownership Rule

Every persisted record belongs to exactly one `conversation_id`.

```text
user
  └── conversation
        ├── messages
        ├── attachments (original uploads)
        │     └── document / chunks / embeddings
        ├── agent_runs
        │     └── analysis_workspaces
        │           └── artifacts / generated files
        └── citations
```

There is no cross-conversation attachment or artifact sharing. A user may
upload the same file to two conversations, but it is stored as two distinct
attachments. This deliberately makes deletion predictable.

## Deletion Contract

Deleting a conversation means deleting all and only records related to that
conversation:

```text
DELETE conversation
  -> messages and citation metadata
  -> uploaded attachment bytes and previews
  -> parsed documents
  -> document chunks and pgvector embeddings
  -> agent runs and event logs
  -> analysis workspaces
  -> dashboards, charts, reports, scripts, and generated files
```

The deletion is a single database transaction with foreign-key `ON DELETE
CASCADE`. It cannot delete another conversation's files, RAG data, or agent
artifacts because every descendant is constrained by its own conversation ID.

A user account may be deleted separately; that cascades to all of that user's
conversations.

## Cloud SQL Schema

### 1. Identity and conversations

```text
users
  id UUID PK
  firebase_uid TEXT UNIQUE
  email TEXT
  display_name TEXT
  created_at, updated_at

conversations
  id UUID PK
  user_id UUID FK users(id) ON DELETE CASCADE
  title TEXT
  created_at, updated_at
```

### 2. Messages and citations

```text
messages
  id UUID PK
  conversation_id UUID FK conversations(id) ON DELETE CASCADE
  role ENUM(user, assistant, system)
  content TEXT
  created_at
  dashboard_artifact JSONB NULL

message_citations
  id UUID PK
  message_id UUID FK messages(id) ON DELETE CASCADE
  conversation_id UUID FK conversations(id) ON DELETE CASCADE
  attachment_id UUID NULL
  kind ENUM(document, web, generated_artifact)
  label TEXT
  url TEXT NULL
  excerpt TEXT NULL
  chunk_index INTEGER NULL
```

Web citations retain title, URL, and snippet. Document citations retain the
attachment ID, exact retrieved chunk, and chunk index so a click can open the
correct file preview.

### 3. Uploaded files

```text
attachments
  id UUID PK
  conversation_id UUID FK conversations(id) ON DELETE CASCADE
  user_id UUID FK users(id) ON DELETE CASCADE
  original_name TEXT
  content_type TEXT
  size_bytes BIGINT
  sha256 TEXT
  content BYTEA NOT NULL
  preview_text TEXT NULL
  upload_status ENUM(uploaded, processing, ready, failed)
  error_message TEXT NULL
  created_at
```

- Original bytes are stored in `BYTEA`, satisfying the Cloud SQL-only
  requirement.
- Files are streamed from the database for download; they are never embedded
  in Firestore messages.
- Initial guardrails: 20 MB per attachment, 100 MB per conversation. These
  are configurable and enforced before database insertion.
- Previews derive from the original attachment: browser PDF viewer for PDFs,
  parsed text for DOCX, sheet data for Excel, table rows for CSV, and image
  bytes for images.

### 4. RAG documents and vectors

```text
documents
  id UUID PK
  attachment_id UUID UNIQUE FK attachments(id) ON DELETE CASCADE
  conversation_id UUID FK conversations(id) ON DELETE CASCADE
  user_id UUID FK users(id) ON DELETE CASCADE
  extracted_text TEXT
  page_count INTEGER
  chunk_count INTEGER
  indexed_at

document_chunks
  id UUID PK
  document_id UUID FK documents(id) ON DELETE CASCADE
  conversation_id UUID FK conversations(id) ON DELETE CASCADE
  user_id UUID FK users(id) ON DELETE CASCADE
  chunk_index INTEGER
  content TEXT
  embedding VECTOR(768)
```

Default retrieval filters by both `user_id` and `conversation_id`. Therefore
RAG in one workspace only searches that workspace's uploaded documents.

### 5. Agent runs and analysis workspaces

```text
agent_runs
  id UUID PK
  conversation_id UUID FK conversations(id) ON DELETE CASCADE
  user_id UUID FK users(id) ON DELETE CASCADE
  status ENUM(queued, running, completed, failed)
  plan JSONB
  events JSONB
  started_at, completed_at

analysis_workspaces
  id UUID PK
  conversation_id UUID FK conversations(id) ON DELETE CASCADE
  agent_run_id UUID FK agent_runs(id) ON DELETE CASCADE
  title TEXT
  summary TEXT
  created_at, updated_at

workspace_artifacts
  id UUID PK
  workspace_id UUID FK analysis_workspaces(id) ON DELETE CASCADE
  conversation_id UUID FK conversations(id) ON DELETE CASCADE
  kind ENUM(dashboard, chart, report, script, dataset, html)
  title TEXT
  content JSONB NULL
  binary_content BYTEA NULL
  mime_type TEXT NULL
  created_at
```

Charts, generated datasets, downloadable reports, code scripts, and dashboard
state are stored as workspace artifacts. The UI restores them whenever the
conversation reopens.

## APIs

### Conversation restoration

- `GET /chat/conversations` — user-owned conversation list.
- `GET /chat/conversations/{id}` — messages, agent-workspace summary, and
  attachment metadata.
- `DELETE /chat/conversations/{id}` — ownership check, transaction, cascade
  deletion, audit event, `204` response.

### Workspace Files

- `GET /chat/conversations/{id}/attachments` — paginated file list/status.
- `GET /chat/attachments/{id}/preview` — authenticated preview payload.
- `GET /chat/attachments/{id}/download` — authenticated streaming download.
- `DELETE /chat/attachments/{id}` — optional individual-file deletion; removes
  its RAG document/chunks/citations and leaves the conversation intact.

### Analysis workspace

- `GET /chat/conversations/{id}/workspaces`
- `GET /chat/workspaces/{id}`
- `GET /chat/artifacts/{id}/download`

All endpoints query by `user_id` plus resource ID, returning `404` for a
resource the caller does not own.

## End-to-End Flows

### Upload and RAG indexing

```text
1. User attaches file to a conversation.
2. Backend validates ownership, MIME type, size, and checksum.
3. Insert attachment bytes + metadata in Cloud SQL.
4. Stream SSE: uploaded -> processing -> indexed/failed.
5. For PDF/DOCX, extract text/OCR and create document chunks.
6. Generate Vertex embeddings and insert pgvector rows.
7. Mark attachment ready and return attachment ID.
8. Workspace Files refreshes immediately.
```

### Reopening a conversation days later

```text
1. Frontend loads conversation.
2. Backend returns messages, attachments, agent runs, workspaces, and artifacts.
3. Workspace Files displays persisted file names/types/status.
4. File click calls preview/download API.
5. Canvas restores the latest or selected analysis workspace.
6. RAG follow-up queries search that conversation's stored chunks.
```

### Deleting a conversation

```text
1. User confirms delete.
2. Backend verifies user owns conversation.
3. Database deletes conversations row in a transaction.
4. FK cascades remove messages, attachments, vectors, agent data, and artifacts.
5. UI removes conversation and resets Workspace Files/Canvas.
```

## Implementation Sequence

### Phase 1 — Database foundation

1. Create SQLAlchemy models, Alembic migrations, and pgvector extension.
2. Add indexes, foreign keys, check constraints, byte-size limits, and cascade
   behavior.
3. Add repository layer and Cloud SQL pool lifecycle.
4. Add migration tests proving a conversation delete removes descendants but
   cannot affect another conversation.

### Phase 2 — Replace Firestore conversations

1. Upsert Cloud SQL users from validated Firebase tokens.
2. Move conversation list/open/create/delete and message persistence to SQL.
3. Preserve current frontend API response shapes where possible.
4. Remove Firestore runtime reads/writes for chats.

### Phase 3 — Persistent files and previews

1. Store new upload bytes in `attachments`.
2. Add secure preview/download APIs.
3. Replace session-derived Workspace Files with persisted attachment queries.
4. Add PDF, DOCX, CSV, XLS/XLSX, image, and generic download states.
5. Add attachment-processing states and retry UI.

### Phase 4 — Conversation-scoped RAG

1. Link parsed documents to attachments.
2. Persist chunks and embeddings under the attachment/conversation.
3. Retrieve only from selected conversation documents by default.
4. Make citations open attachment previews at the cited chunk.

### Phase 5 — Agent and analysis workspace persistence

1. Persist agent run lifecycle/events as SQL rows.
2. Persist workspace artifacts and generated binary outputs.
3. Restore workspaces/canvas when conversations reopen.
4. Cascade-delete all workspaces and artifacts with conversation deletion.

### Phase 6 — Firestore migration and retirement

1. Export Firestore conversations/messages/memories and recoverable attachment
   payloads to an import staging table.
2. Import into Cloud SQL, preserving owner and conversation relationships.
3. Record items without original files as `legacy metadata only`; their
   existing text/embeddings can remain searchable, but a full preview requires
   re-upload.
4. Reconcile counts and test reopening/deleting migrated conversations.
5. Switch feature flag to Cloud SQL only, then remove Firestore code, IAM,
   Terraform resources, and client restrictions after acceptance.

## Acceptance Criteria

- A user reopening an old conversation sees its complete chat, file list,
  previews/downloads, RAG citations, agent runs, and analysis workspaces.
- A new upload survives refresh, logout/login, and later return.
- A RAG follow-up uses only documents from the active conversation unless the
  user explicitly chooses a cross-workspace search.
- Deleting one conversation deletes every related byte, vector, message,
  citation, agent run, workspace, and artifact, while another conversation for
  the same user remains unchanged.
- No runtime application data is read from or written to Firestore.