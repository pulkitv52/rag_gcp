# Plan 04 — Interactive Canvas & Artifacts Workspace

> **Goal**: Provide a split-pane interactive canvas for code snippets, markdown reports, live React/HTML previews, and **Mermaid.js architectural diagrams**.  
> **Key Impact**: Upgrades the chat UI to a professional IDE-like workspace (similar to Claude Artifacts and OpenAI Canvas).

---

## 1. UI Layout Overview

```
┌───────────────────────────────────────┬───────────────────────────────────────┐
│              Chat Panel               │           Interactive Canvas          │
│                                       │                                       │
│ User: Design a GCP architecture       │ [ Tab: Mermaid Diagram ]              │
│                                       │                                       │
│ Atlas: Here is the Cloud Run          │        ┌──────────────┐               │
│ architecture diagram:                 │        │ Firebase SPA │               │
│                                       │        └──────┬───────┘               │
│ ┌──────────────────────────────────┐  │               │ HTTPS                 │
│ │ [Artifact: GCP Cloud Run System] │  │               ▼                       │
│ │  Click to view diagram ➔         │  │        ┌──────────────┐               │
│ └──────────────────────────────────┘  │        │  Cloud Run   │               │
│                                       │        └──────────────┘               │
└───────────────────────────────────────┴───────────────────────────────────────┘
```

---

## 2. Interactive Features

1. **Mermaid.js Diagram Rendering**:
   - Parses ```mermaid blocks automatically and renders interactive SVG flowcharts, sequence diagrams, and architecture maps directly on screen.

2. **Side-by-Side Code Workspace**:
   - Syntax-highlighted code editor with copy code, download file, and line-by-line diff viewer.

3. **Live HTML/CSS Sandbox Preview**:
   - Renders generated HTML/JS snippets inside a secure, sandboxed `<iframe>` for instant visual prototyping.

---

## 3. Implementation Steps

1. **Frontend Artifact Parser (`frontend/src/lib/artifactParser.ts`)**:
   - Detects structured artifacts in markdown stream (`<artifact type="..." title="...">`).

2. **Canvas Component (`frontend/src/components/Canvas.tsx`)**:
   - Implements resizable split pane (`react-resizable-panels`).
   - Renders tab views for Code, Mermaid Diagrams, and Web Preview.

3. **Mermaid Integration (`frontend/package.json`)**:
   - Installs `mermaid` npm package (`npm install mermaid`).
   - Initializes `mermaid.initialize({ startOnLoad: false, theme: 'dark' })`.

4. **Firebase Hosting Deployment**:
   - Rebuilds and deploys updated bundle to Firebase Hosting (`ask-atlas-504009.web.app`).

---

## 4. Value Add
- Instant visual verification of architecture diagrams and code without leaving the browser!
