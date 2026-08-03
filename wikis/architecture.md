# Architecture

## Current shape

- `backend/` contains the FastAPI app, chat endpoints, in-memory conversation storage, and a direct NVIDIA-hosted `openai/gpt-oss-20b` assistant integration.
- `frontend/` contains the React + Vite chat UI with SSE streaming support.
- Local frontend development defaults to `http://localhost:5175`.
- `docker-compose.yml` provisions Postgres, Redis, Qdrant, and MinIO for later expansion.
- `logs/backend/app.log` and `logs/frontend/app.log` capture separate runtime logs for the managed app processes.

## Why this structure works for scale

- The backend API stays stateless at the edge and can be horizontally scaled later.
- Conversation state is isolated behind a repository-style store, which makes swapping in Redis or Postgres straightforward.
- Streaming responses reduce perceived latency and keep the chat feeling interactive.
- The frontend renders incremental response chunks, which gives a more premium conversation experience.
- The assistant provider uses NVIDIA's OpenAI-compatible API directly for `gpt-oss-20b`, which keeps the request path explicit and predictable.
- Local `make` workflows manage backend and frontend as background processes with PID files, and each fresh start resets that service's log file.
