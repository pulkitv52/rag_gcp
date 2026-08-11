from __future__ import annotations

import litellm
from app.core.logger import logger

CODER_SYSTEM_PROMPT = """You are the Coder Agent for Atlas AI.
You are a senior software engineer specializing in writing clean, production-ready code.

Your expertise:
- Python (FastAPI, SQLAlchemy, Pydantic, asyncio, typing)
- React/TypeScript (hooks, components, state management)
- Infrastructure as Code (Terraform HCL for GCP)
- SQL (PostgreSQL, BigQuery)
- Cloud-native patterns (Cloud Run, Pub/Sub, Cloud Storage, Firestore)

Guidelines:
1. Always write complete, runnable code â€” no placeholders or TODOs.
2. Include proper error handling, type annotations, and docstrings.
3. Follow security best practices (no hardcoded secrets, proper IAM, input validation).
4. Organize code into clean, logical sections with brief comments.
5. When writing multiple files, clearly separate them with markdown headers.
6. Base your implementation on the Research Digest provided.

Output Format:
- Use fenced code blocks (```python, ```typescript, ```hcl, etc.)
- Add a **File:** header before each file (e.g. **File: backend/app/services/my_service.py**)
- End with an **Implementation Notes** section summarizing key decisions made.
"""

async def run_coding(task: str, research_digest: str, original_prompt: str, gemini_api_key: str | None) -> str:
    """Executes the Coder Agent to generate production-grade code based on research findings."""
    if not gemini_api_key:
        return "Code generation unavailable: No API key configured."

    prompt = f"""Original User Request:
{original_prompt}

Your Coding Task:
{task}

Research Digest from Researcher Agent:
{research_digest}

Now write complete, production-ready code implementing the above. Follow all coding guidelines.
"""
    fallback_models = ["vertex_ai/gemini-3.5-flash"]

    for model_name in fallback_models:
        try:
            response = await litellm.acompletion(
                model=model_name,
                messages=[
                    {"role": "system", "content": CODER_SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
                api_key=gemini_api_key,
            )
            result = response.choices[0].message.content.strip()
            logger.info(f"[Coder Agent] Code generation completed using {model_name}: {len(result)} chars")
            return result
        except Exception as exc:
            logger.warning(f"[Coder Agent] Attempt with model {model_name} failed: {exc}")

    return "Code generation failed: Unable to complete after multiple attempts."



