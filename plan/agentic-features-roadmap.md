# Master Roadmap — Agentic AI & Advanced Features

> **Target Architecture**: Scale-to-Zero Serverless GCP (Cloud Run + Firestore + Firebase + Gemini / NVIDIA NIM)  
> **Project ID**: `ask-atlas-504009`

---

## 🎯 Architecture Overview

```
                          ┌────────────────────────┐
                          │   Firebase Hosting     │
                          │   (React SPA + Canvas) │
                          └───────────┬────────────┘
                                      │ HTTPS / SSE
                                      ▼
                          ┌────────────────────────┐
                          │    Cloud Run API       │
                          │   (FastAPI Engine)     │
                          └─────┬────────────┬─────┘
                                │            │
            ┌───────────────────┴──┐      ┌──┴────────────────────┐
            ▼                      ▼      ▼                       ▼
   ┌─────────────────┐   ┌──────────────────┐   ┌───────────────────┐
   │ Firestore NoSQL │   │  Agentic Tooling │   │  Gemini 2.5 /     │
   │ (Users, Convs,  │   │  (Web Search,    │   │  NVIDIA NIM       │
   │  User Memory)   │   │   Python Runner) │   │  LLM Engines      │
   └─────────────────┘   └──────────────────┘   └───────────────────┘
```

---

## Phase A: Agentic Tool-Calling & ReAct Execution Loop

### 1. Objective
Empower Atlas to dynamically decide when to call external tools (Web Search, Web Scraper, Python Code Execution) using Function Calling / ReAct loop before constructing the final answer.

### 2. Components
- **`app/services/tools.py`**:
  - `web_search(query: str)`: Searches live internet data for current news, prices, and stock figures.
  - `fetch_url(url: str)`: Scrapes and extracts body text from target webpages.
  - `python_interpreter(code: str)`: Safely evaluates math and data analysis expressions.
- **`app/services/assistant.py`**:
  - Multi-turn function execution loop (`litellm` function calling).
  - Sends tool output back to model to construct response.
- **Frontend Streaming UI**:
  - Render tool execution badges (*e.g. "🌐 Searched web for 'gold prices today'...", "🔍 Extracted webpage..."*).

---

## Phase B: Agentic Long-Term Memory (User Context Knowledge Base)

### 1. Objective
Enable Atlas to automatically extract, store, and remember user facts, preferences, and technical stack details across chat sessions without requiring repeated prompts.

### 2. Components
- **Firestore Collection**: `user_memory` (`id`, `user_id`, `fact`, `category`, `created_at`).
- **Memory Extractor Engine**:
  - Asynchronously inspects user messages after each turn for new personal facts (*e.g., "I am building a React app on GCP"*).
  - Automatically saves extracted facts to Firestore.
- **Memory Context Injector**:
  - Queries user memories from Firestore and injects them into system prompt at the start of each session.
- **Frontend Memory Vault**:
  - Settings view allowing users to view, edit, or delete saved memories.

---

## Phase C: Interactive Canvas & Artifacts Workspace

### 1. Objective
Provide a split-pane interactive canvas for code snippets, markdown reports, live React/HTML previews, and **Mermaid.js architectural diagrams**.

### 2. Components
- **Frontend Dual-Pane Layout**:
  - Main chat interface on left; expandable interactive canvas on right.
- **Artifact Handlers**:
  - 📜 **Code / Text Artifacts**: Syntax highlighting, line numbers, copy & download.
  - 📊 **Mermaid Diagram Renderer**: Automatically renders `mermaid` code blocks into interactive architecture flowcharts.
  - 🌐 **Live Web Preview**: Runs generated HTML/CSS/JS in an isolated iframe sandbox.

---

## Phase D: Multi-Agent Orchestration System

### 1. Objective
Execute complex multi-step tasks using a coordinated team of autonomous subagents directed by a Router / Supervisor Agent.

### 2. Subagent Roles
- 👑 **Supervisor / Router Agent**: Analyzes user request and creates execution plan.
- 🔍 **Researcher Agent**: Performs deep web searching and document extraction.
- 💻 **Coder Agent**: Writes, tests, and verifies code.
- 🧐 **Critic / Fact-Checker Agent**: Evaluates accuracy and refines formatting before returning the answer.

---

## Phase E: Enterprise Document & Image RAG

### 1. Objective
Allow users to upload PDFs, text documents, and images for hybrid search and visual Q&A.

### 2. Components
- **Google Cloud Storage (GCS)**: `gs://ask-atlas-504009-user-uploads`.
- **Firestore Vector Search**: Index chunks using 1024-dim embeddings (`find_nearest`).
- **Multimodal Visual RAG**: Deep analysis of charts and diagrams using Gemini Vision.
