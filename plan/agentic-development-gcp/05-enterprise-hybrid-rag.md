# Plan 05 — Enterprise Hybrid RAG & Multimodal Intelligence

> **Goal**: Allow users to upload PDFs, text documents, and images for hybrid search and visual Q&A on GCP.  
> **Key Impact**: Enables enterprise document search across internal PDFs, policies, and visual diagrams using Firestore Native Vector Search.

---

## 1. System Architecture

```
User Uploads PDF / Image
       │
       ▼
Google Cloud Storage (GCS Bucket: gs://ask-atlas-504009-user-docs)
       │
       ▼ Cloud Run Ingestion Worker
Document Parser & Chunking (Docling / PyPDF / Vision API)
       │
       ▼ Text / Image Embedding (768 / 1024 dims)
Firestore Collection (`document_chunks` with Vector Index)
       │
       ▼ User Search Query
Firestore Vector Search (`find_nearest`) + Keyword Search (Hybrid RAG)
       │
       ▼
Relevant Citations & Visual Page Analysis returned to Atlas
```

---

## 2. GCP Components Required

1. **Google Cloud Storage (GCS)**:
   - Bucket `gs://ask-atlas-504009-user-docs` for secure document storage.
2. **Firestore Native Vector Search**:
   - Vector index on `document_chunks` collection using cosine distance.
3. **Gemini 2.5 Flash Vision**:
   - Analyzes chart images and PDF diagrams for multimodal context extraction.

---

## 3. Implementation Steps

1. **Terraform Storage Addition (`terraform/main.tf`)**:
   - Provision `google_storage_bucket.user_docs` with uniform bucket-level access.

2. **Ingestion Service (`backend/app/services/ingestion.py`)**:
   - Parse uploaded PDFs into text chunks.
   - Embed chunks using Vertex AI / LiteLLM embedding model (`text-embedding-004`).
   - Store vectors in Firestore `document_chunks` collection.

3. **Hybrid Search Service (`backend/app/services/rag.py`)**:
   - Perform `find_nearest` vector search in Firestore.
   - Fuse vector search results with BM25 keyword matching (Reciprocal Rank Fusion).

4. **Frontend Upload Dropzone (`frontend/src/components/DocumentUpload.tsx`)**:
   - Drag-and-drop PDF and image upload interface with document selection toggles.
