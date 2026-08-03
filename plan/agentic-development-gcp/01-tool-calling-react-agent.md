# Plan 01 — ReAct Tool-Calling Agent

> **Goal**: Enable Atlas to autonomously execute tools (Web Search, Web Scraper, Python Code Execution) before generating answers.  
> **Key Impact**: Resolves static knowledge cutoffs, provides live real-time web info (stock prices, current events), and enables precise data calculations.

---

## 1. System Architecture

```
User Prompt ("What is the current price of gold?")
       │
       ▼
Cloud Run FastAPI (/api/chat/stream)
       │
       ▼
LLM Function Call Selection ("web_search(query='gold price today')")
       │
       ├─► Tool 1: web_search() ──► Fetches live web results
       ├─► Tool 2: fetch_url()   ──► Scrapes target webpage
       └─► Tool 3: run_python()  ──► Evaluates data / math
       │
       ▼ Returns Tool Results to LLM
Synthesizes Final Answer with Citations & Real-Time Data
```

---

## 2. Tools to Implement

### Tool 1: `web_search(query: str)`
- **Function**: Queries DuckDuckGo / Tavily / Serper API for real-time web results.
- **Output**: List of `{ title, url, snippet }`.

### Tool 2: `fetch_url(url: str)`
- **Function**: Uses `httpx` and `BeautifulSoup4` to extract main text from any web page.
- **Output**: Cleaned markdown/text content of the webpage.

### Tool 3: `python_interpreter(code: str)`
- **Function**: Executes Python calculations securely inside an isolated sub-process.
- **Output**: Standard output (`stdout`) or evaluation result.

---

## 3. Implementation Steps

1. **Backend Service (`backend/app/services/tools.py`)**:
   - Define Python functions for `web_search`, `fetch_url`, `python_interpreter`.
   - Export OpenAI / Gemini compatible tool JSON schemas (`tools` array).

2. **Assistant Extension (`backend/app/services/assistant.py`)**:
   - Add tool schemas parameter to `litellm.acompletion(..., tools=TOOL_SCHEMAS)`.
   - Implement execution loop:
     - Check if `response.choices[0].message.tool_calls` exists.
     - Execute corresponding Python tool function asynchronously.
     - Pass tool output message (`role: "tool"`, `tool_call_id`) back to model to construct final answer.

3. **API Streaming Route (`backend/app/api/routes/chat.py`)**:
   - Emit SSE status events to frontend:
     - `event: tool_start` -> `{"tool_name": "web_search", "query": "..."}`
     - `event: tool_end` -> `{"tool_name": "web_search", "status": "done"}`

4. **Frontend UI Extension (`frontend/src/App.tsx` & `styles.css`)**:
   - Render animated tool badges during response generation:
     - 🌐 *Searching web for "gold price today"...*
     - 🔍 *Extracting content from bloomberg.com...*

---

## 4. Cost & Free Tier Impact
- **Cloud Run**: Negligible compute overhead (uses existing 1GiB container).
- **Search API**: Free tier available (DuckDuckGo search = $0, Tavily free tier = 1,000 queries/mo).
