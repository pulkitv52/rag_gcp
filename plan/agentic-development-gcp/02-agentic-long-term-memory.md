# Plan 02 — Agentic Long-Term Memory & User Knowledge Graph

> **Goal**: Enable Atlas to automatically remember personal facts, technical preferences, and background context across chat sessions without requiring repeated user prompts.  
> **Key Impact**: Creates a highly personalized assistant experience that builds rapport and retains context across days, weeks, and months.

---

## 1. System Architecture

```
User Message ("I'm building a React frontend with Tailwind on GCP Cloud Run")
       │
       ├───────────────────────────────┐
       ▼                               ▼
Standard Chat Response          Asynchronous Background Task
                                       │
                                       ▼
                         LLM Memory Extractor Engine
                         ("Extract personal facts / tech stack")
                                       │
                                       ▼ Fact Extracted:
                         {"fact": "Uses React & Tailwind on GCP", "category": "tech_stack"}
                                       │
                                       ▼ Saved to Firestore
                         user_memory collection
```

---

## 2. Firestore Schema

Collection: `user_memory`
```json
{
  "id": "mem_98a7c14e",
  "user_id": "66f11e44-f6a9-4b39-a916-bfaa28f28f8f",
  "fact": "Prefers concise Python code examples with typing annotations",
  "category": "user_preference",
  "source_conversation_id": "ade06cb0-3d1e-4d11-bd62-6cffadd0ced6",
  "created_at": "2026-08-03T10:00:00Z",
  "updated_at": "2026-08-03T10:00:00Z"
}
```

---

## 3. Implementation Steps

1. **Memory Service (`backend/app/services/memory.py`)**:
   - `extract_user_memories(user_message: str, assistant_reply: str) -> list[dict]`: Runs lightweight LLM pass to detect new durable facts.
   - `save_user_memory(db: firestore.AsyncClient, user_id: str, memory_dict: dict)`: Writes unique facts to `user_memory` collection.
   - `get_user_memories(db: firestore.AsyncClient, user_id: str) -> list[dict]`: Fetches active memories for prompt context injection.

2. **Prompt Injection (`backend/app/services/assistant.py`)**:
   - Pre-fetches memories for current `user_id`.
   - Appends a `[USER MEMORY & PREFERENCES]` block to the system prompt:
     ```
     [USER MEMORY & PREFERENCES]
     - User is a GCP Cloud Architect using FastAPI and React.
     - User prefers manual Terraform deployment over CI/CD.
     ```

3. **Frontend Memory Vault View (`frontend/src/components/MemoryVault.tsx`)**:
   - Adds a modal/tab in the UI where users can view all saved facts, edit them, or delete out-of-date memories.

---

## 4. Cost & Free Tier Impact
- **Storage**: Firestore free tier includes 1 GiB of data and 20,000 document writes/day.
- **Compute**: Asynchronous background extraction pass uses low-cost `gemini-1.5-flash` (~$0.0001 per memory pass).
