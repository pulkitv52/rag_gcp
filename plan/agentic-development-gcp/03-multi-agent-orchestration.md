# Plan 03 — Multi-Agent Orchestration Engine

> **Goal**: Execute complex multi-step user tasks using a team of specialized subagents coordinated by a Supervisor Router Agent.  
> **Key Impact**: Allows Atlas to solve deep, multi-phase technical queries (e.g. *"Design a complete GCP microservice architecture, write Terraform HCL, review security, and generate a Mermaid diagram"*).

---

## 1. Multi-Agent Architecture

```
                       ┌─────────────────────────┐
                       │  Supervisor Agent       │
                       │  (Router & Task Planner)│
                       └────────────┬────────────┘
                                    │
           ┌────────────────────────┼────────────────────────┐
           ▼                        ▼                        ▼
┌────────────────────┐   ┌────────────────────┐   ┌────────────────────┐
│  Researcher Agent  │   │   Coder Agent      │   │   Critic / Auditor │
│  (Data Extraction) │   │ (Code & Terraform) │   │ (Security & Fact)  │
└────────────────────┘   └────────────────────┘   └────────────────────┘
```

---

## 2. Agent Roles & Specifications

| Agent Name | Primary Responsibility | Input / Output |
|------------|------------------------|----------------|
| **Supervisor Agent** | Breaks down request into sub-tasks, assigns roles, and aggregates final answer. | Request ➔ Task Plan ➔ Final Synthesis |
| **Researcher Agent** | Gathers technical documentation, API schemas, and web search results. | Search Query ➔ Structured Research Digest |
| **Coder Agent** | Writes clean Python, React, SQL, or Terraform code based on specs. | Specifications ➔ Formatted Code Artifacts |
| **Critic / Auditor Agent** | Audits generated code for bugs, missing imports, and GCP security best practices. | Draft Code ➔ Verification Report & Patches |

---

## 3. Implementation Steps

1. **Agent Definitions (`backend/app/agents/`)**:
   - `supervisor.py`: Task router prompt and delegation loop.
   - `researcher.py`: Specialist prompt with web search access.
   - `coder.py`: Specialist prompt with code generation guidelines.
   - `critic.py`: Specialist prompt configured to challenge hypotheses and verify syntax.

2. **Orchestration Workflow (`backend/app/services/orchestrator.py`)**:
   - Executes multi-agent sequence asynchronously using Python `asyncio`.
   - Passes context outputs between subagents (`Researcher -> Coder -> Critic -> Supervisor`).

3. **Frontend Agent Flow UI (`frontend/src/components/AgentProgress.tsx`)**:
   - Renders interactive step-by-step progress cards in real time:
     - 👑 *Supervisor: Creating execution plan...*
     - 🔍 *Researcher: Searching GCP documentation for Cloud Run IAM...*
     - 💻 *Coder: Generating Terraform HCL...*
     - 🧐 *Critic: Verified security compliance. Complete!*

---

## 4. Cost & Free Tier Impact
- Executes on existing Cloud Run container instances.
- Uses `gemini-3.5-flash` for high speed and low cost across all agent steps.
