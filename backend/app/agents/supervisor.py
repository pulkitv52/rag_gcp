from __future__ import annotations

import json
import litellm
from app.core.logger import logger

SUPERVISOR_SYSTEM_PROMPT = """You are the Supervisor Router Agent for Atlas AI.
Your job is to analyze user requests and decide if they require a Multi-Agent Orchestration Team (Researcher, Coder, Critic) or a direct single-pass response.

Criteria for Multi-Agent Orchestration (is_complex = true):
- Building complete applications or complex multi-file architectures.
- Writing code combined with infrastructure (e.g. FastAPI + Terraform + Cloud Run).
- In-depth technical research requiring doc search, code generation, and security auditing.

If is_complex = false:
Return {"is_complex": false, "plan_summary": "Direct response", "steps": []}

If is_complex = true:
Return a JSON object with:
- "is_complex": true
- "plan_summary": "Short 1-sentence overview of execution workflow"
- "steps": List of objects with "role" ("researcher", "coder", or "critic") and "task" (specific instruction for that subagent).

JSON Schema Output:
{
  "is_complex": true,
  "plan_summary": "...",
  "steps": [
    {"role": "researcher", "task": "..."},
    {"role": "coder", "task": "..."},
    {"role": "critic", "task": "..."}
  ]
}
"""

async def evaluate_request(user_prompt: str, gemini_api_key: str | None) -> dict:
    """Evaluates whether user prompt requires multi-agent orchestration team."""
    if not gemini_api_key or len(user_prompt.strip()) < 15:
        return {"is_complex": False, "plan_summary": "Direct response", "steps": []}

    fallback_models = ["vertex_ai/gemini-3.5-flash"]
    for model_name in fallback_models:
        try:
            response = await litellm.acompletion(
                model=model_name,
                messages=[
                    {"role": "system", "content": SUPERVISOR_SYSTEM_PROMPT},
                    {"role": "user", "content": f"User Prompt: {user_prompt}"},
                ],
                api_key=gemini_api_key,
            )
            content = response.choices[0].message.content.strip()
            if content.startswith("```"):
                content = content.split("\n", 1)[-1].rsplit("```", 1)[0].strip()

            data = json.loads(content)
            logger.info(f"[Supervisor Agent] Analyzed prompt. is_complex={data.get('is_complex')}, steps={len(data.get('steps', []))}")
            return data
        except Exception as exc:
            logger.warning(f"[Supervisor Agent] Evaluation with model {model_name} failed: {exc}")

    return {"is_complex": False, "plan_summary": "Direct response", "steps": []}



