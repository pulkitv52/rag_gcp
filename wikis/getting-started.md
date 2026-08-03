# Getting Started

## Local development

1. Copy `.env.example` to `.env`.
2. Start the infra with `docker compose up -d postgres redis qdrant minio`.
3. Install backend dependencies and run the API.
4. Install frontend dependencies and run the UI.

## Next step for a real chatbot

Wire the `ChatAssistant` service in `backend/app/services/assistant.py` to your preferred LLM provider or internal inference service. The current implementation is deterministic so the app is runnable immediately, but the service boundary is ready for a production model integration.

