# Cloud SQL Document RAG Implementation Plan

## Objective

Add persistent, document-grounded retrieval to Atlas while retaining Firestore
for authentication, conversations, and long-term user memories. Uploaded PDF
and DOCX documents will be parsed, chunked, embedded, and stored in Cloud SQL
for PostgreSQL with `pgvector`; each chat turn will retrieve only the most
relevant chunks for the signed-in user before generating an answer.

## Target Architecture

```text
Browser
  -> Cloud Run / FastAPI
       -> Firestore: users, conversations, memories
       -> Cloud SQL PostgreSQL + pgvector: documents and chunks
       -> Vertex AI embeddings: document chunks and user query
       -> Gemini / NVIDIA: final grounded response
```

The Cloud Run service connects to Cloud SQL using the Cloud SQL Python
Connector and its service account. No public database IP, database password,
or connection string is exposed to the browser.

## Scope and Decisions

- Keep Firestore as the source of truth for conversation history and memory.
- Use a separate Cloud SQL PostgreSQL database only for document metadata and
  vectors.
- Use Vertex AI text embeddings with a configurable model and vector dimension.
- Enable `pgvector` and use cosine-distance nearest-neighbour queries.
- Scope every document and retrieval query to the authenticated user.
- Persist original files only when Cloud Storage is introduced later; this phase
  stores parsed text chunks and safe metadata in Cloud SQL.
- Preserve the current attachment flow, but replace whole-document prompt
  injection with retrieved, bounded context and citations.

## Implementation Phases

### 1. Dependencies, settings, and schema

1. Add the PostgreSQL async driver, Cloud SQL Python Connector, SQLAlchemy,
   Alembic, `pgvector`, and the Vertex AI SDK to `backend/pyproject.toml`.
2. Add settings for `CLOUD_SQL_INSTANCE_CONNECTION_NAME`, database name/user/
   password, pool limits, embedding model, embedding dimension, retrieval
   result count, and retrieved-context character limit.
3. Add matching non-secret placeholders to `.env.example`; keep all real
   credentials out of source control.
4. Create SQLAlchemy models and an Alembic migration for:
   - `documents`: UUID, owner user ID, original filename, media type, checksum,
     status, timestamps, and chunk count.
   - `document_chunks`: UUID, document ID, owner user ID, chunk index, text,
     embedding vector, token/character count, and timestamps.
5. Enable the `vector` extension and create user/document indexes plus an HNSW
   vector index appropriate for the selected embedding dimension.

### 2. Cloud SQL infrastructure

1. Enable `sqladmin.googleapis.com` and required Secret Manager APIs.
2. Provision a Cloud SQL PostgreSQL instance, database, application user, and
   private password stored in Secret Manager.
3. Grant the Cloud Run service account `roles/cloudsql.client` and narrowly
   scoped Secret Manager access.
4. Inject the instance connection name and database credentials into Cloud Run
   from Terraform without logging secret values.
5. Add Terraform variables, outputs, and documented apply/migration commands.
6. Confirm the desired tier, regional availability, backups, deletion
   protection, and expected monthly cost before applying production Terraform.

### 3. Database connection and repository layer

1. Build an async connection/pool module that supports local `DATABASE_URL`
   development and Cloud Run connector-based production connections.
2. Initialize and dispose the pool with FastAPI lifespan hooks.
3. Add a document repository with parameterized operations for create, replace,
   list, retrieve, and delete; all queries must include the owner user ID.
4. Make the feature fail closed: if RAG is requested and Cloud SQL is not
   configured or unavailable, return a clear `503` response rather than sending
   an ungrounded answer.

### 4. Ingestion and retrieval service

1. Reuse the existing PDF/DOCX extraction service and validate upload size,
   file extension, decoded content, and extracted-text minimums.
2. Normalize text and split it at paragraph/sentence boundaries with overlap;
   retain chunk indices for citations.
3. Generate chunk embeddings in bounded batches with retry-safe error handling.
4. Deduplicate identical uploads for the same user by checksum; replace only
   when the user explicitly chooses a new document.
5. Embed the user query, run a user-scoped cosine nearest-neighbour query, and
   format the top chunks into a bounded `[Retrieved document context]` block.
6. Include filename and chunk identifiers in the block so the assistant can
   cite sources. Instruct the model to state when the answer is not supported
   by retrieved context.

### 5. API and frontend integration

1. Replace `document_rag_enabled`'s current full-document prompt injection with
   ingestion on PDF/DOCX attachment and retrieval on the user’s question.
2. Add document status events to the SSE stream: ingesting, indexed, retrieving,
   and failure.
3. Add document identifiers and retrieval citations to API response schemas and
   conversation message metadata.
4. Update the composer to clearly distinguish document RAG from ordinary file
   attachments, show indexing/retrieval state, and display cited document
   chunks under assistant responses.
5. Ensure selecting Document RAG requires a PDF/DOCX; do not disable unrelated
   tools unless that is an intentional product rule.

### 6. Tests, validation, and documentation

1. Unit-test chunking, context bounds, checksum deduplication, and citation
   formatting.
2. Repository-test owner isolation and similarity-query parameters using a
   test PostgreSQL database or a faithful repository double.
3. API-test rejected uploads, disabled/unconfigured RAG, indexing failures,
   successful retrieved prompts, and SSE status/citation events.
4. Run backend formatting, type checks, and `pytest`; run `pnpm build` for the
   frontend; validate Terraform with `terraform fmt -check` and `terraform
   validate`.
5. Update `README.md`, `wikis/architecture.md`, and the system architecture
   diagram with the final Cloud SQL RAG data flow and operations runbook.

## Delivery Checkpoints

| Checkpoint | Outcome |
| --- | --- |
| Foundation | Cloud SQL, secret handling, IAM, and migrations are defined. |
| Backend | Documents are securely indexed and retrieved per user. |
| Product | Users see indexing state and answer citations. |
| Verification | Tests, build, and Terraform validation pass. |

## Risks and Mitigations

- **Cloud SQL cost and scale-to-zero mismatch:** Cloud SQL has baseline cost;
  review sizing and lifecycle settings before apply.
- **Embedding model dimension changes:** make the dimension configuration
  explicit and migrate/reindex when it changes.
- **Cross-user data exposure:** enforce owner predicates in every read/write
  query and test isolation.
- **Large or scanned documents:** enforce upload/page/text limits; retain the
  existing OCR fallback and surface extraction failures clearly.
- **Prompt bloat or hallucination:** retrieve a small, bounded set of chunks
  and make citations part of the answer contract.

## Definition of Done

An authenticated user can upload a valid PDF or DOCX, receive indexing status,
ask follow-up questions, and get a streamed answer grounded only in their
retrieved Cloud SQL document chunks with visible citations. Deployment is fully
represented in Terraform, secrets are not committed, and all relevant backend,
frontend, and infrastructure checks pass.
