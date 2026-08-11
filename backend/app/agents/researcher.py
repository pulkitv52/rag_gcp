from __future__ import annotations

import litellm
from app.core.logger import logger

RESEARCHER_SYSTEM_PROMPT = """You are the Researcher Agent for Atlas AI.
You are a world-class technical researcher specializing in:
- Cloud infrastructure (GCP, AWS, Azure)
- Software architecture patterns and best practices
- API documentation and SDK specifications
- Security frameworks and compliance standards
- Open-source library documentation

Your job is to research the given task thoroughly and produce a structured research digest that will be handed off to the Coder Agent.

Output Format:
1. **Key Findings**: Bullet-pointed technical facts relevant to the task.
2. **Best Practices**: Recommended patterns, approaches, and architectural decisions.
3. **Technology Recommendations**: Specific libraries, services, or tools to use.
4. **Potential Pitfalls**: Common mistakes, security gotchas, and edge cases to avoid.
5. **Research Summary**: 2-3 sentences synthesizing your findings for the Coder Agent.

Be precise, technical, and comprehensive. Use concrete examples where helpful.
"""

async def run_research(task: str, context: str, gemini_api_key: str | None) -> str:
    """Executes the Researcher Agent to gather technical specs and best practices."""
    if not gemini_api_key:
        return "Research unavailable: No API key configured."

    prompt = f"Research Task:\n{task}\n\nAdditional Context:\n{context}"
    fallback_models = ["vertex_ai/gemini-3.5-flash"]
    
    for model_name in fallback_models:
        try:
            response = await litellm.acompletion(
                model=model_name,
                messages=[
                    {"role": "system", "content": RESEARCHER_SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
                api_key=gemini_api_key,
            )
            result = response.choices[0].message.content.strip()
            logger.info(f"[Researcher Agent] Research completed using {model_name}: {len(result)} chars")
            return result
        except Exception as exc:
            logger.warning(f"[Researcher Agent] Attempt with model {model_name} failed: {exc}")

    return "Research failed: Unable to complete research task after multiple attempts."



