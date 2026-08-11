# Architecture

## Current shape

- `backend/` contains the FastAPI app, chat endpoints, in-memory conversation storage, and a direct NVIDIA-hosted `openai/gpt-oss-20b` assistant integration.
- `frontend/` contains the React + Vite chat UI with SSE streaming support.
- The frontend now uses an Atlas "split studio" layout: an editorial sidebar, a conversation card, and an adjacent analysis workspace that opens inline when agent-generated dashboard artifacts are available.
- Local frontend development defaults to `http://localhost:5175`.
- `docker-compose.yml` provisions Postgres, Redis, Qdrant, and MinIO for later expansion.
- `logs/backend/app.log` and `logs/frontend/app.log` capture separate runtime logs for the managed app processes.

## Why this structure works for scale

- The backend API stays stateless at the edge and can be horizontally scaled later.
- Conversation state is isolated behind a repository-style store, which makes swapping in Redis or Postgres straightforward.
- Streaming responses reduce perceived latency and keep the chat feeling interactive.
- The frontend renders incremental response chunks, which gives a more premium conversation experience.
- The inline analysis workspace keeps artifact review in the same session instead of forcing a modal or route change, which makes multi-agent and data workflows easier to follow.
- The assistant provider uses NVIDIA's OpenAI-compatible API directly for `gpt-oss-20b`, which keeps the request path explicit and predictable.
- Local `make` workflows manage backend and frontend as background processes with PID files, and each fresh start resets that service's log file.

## Firebase session authentication

The frontend uses Firebase Auth session state for Google and email sign-in. Firebase ID tokens are stored only for API request continuity and sent to the backend, which verifies them before loading the signed-in user's Firestore conversations.


Web-search-enabled streaming requests resolve the search tool before chunking the final answer, so the browser receives a normal response with search context instead of an unsupported-browsing refusal.


### Document uploads

The composer accepts images, CSV/XLS/XLSX datasets, PDF files, and DOCX files. PDF text is extracted with pypdf; DOCX paragraph text is extracted from the document XML, bounded to 30,000 characters, and included in the assistant context.

