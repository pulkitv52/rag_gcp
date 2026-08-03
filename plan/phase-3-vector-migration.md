# Phase 3 — Vector Search Migration (Omitted)

> **STATUS**: **OMITTED / NOT APPLICABLE**
> 
> The project architecture has been updated to remove RAG (Retrieval-Augmented Generation), vector databases (Qdrant), document embeddings (`nv-embedqa-e5-v5`), and document parsing.
> 
> Atlas Chatbot now functions purely as a conversational AI chatbot with message history persistence in Firestore.

---

## Migration Summary

- **Phase 2** (Firestore Migration) handles user authentication and conversation history persistence.
- **Phase 3** (Vector Search & Embeddings) is bypassed.
- **Phase 4** proceeds directly to containerizing the FastAPI conversational backend and deploying to Cloud Run.

---

➡️ [Proceed to Phase 4 — Containerization & Cloud Run Deployment](./phase-4-containerization.md)
