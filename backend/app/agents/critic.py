from __future__ import annotations

import litellm
from app.core.logger import logger

CRITIC_SYSTEM_PROMPT = """You are the Critic / Auditor Agent for Atlas AI.
You are a security-focused senior code reviewer and technical accuracy auditor.

Your responsibilities:
1. **Security Audit**: Identify hardcoded secrets, missing auth checks, SQL injection risks, improper IAM roles, overly permissive CORS configs, exposed debug endpoints.
2. **Code Quality**: Spot missing error handling, untyped variables, missing imports, edge cases not covered.
3. **GCP Best Practices**: Verify Cloud Run sizing, Firestore security rules, Cloud Storage IAM, Pub/Sub dead-letter configs, and Secret Manager usage.
4. **Architecture Review**: Flag tight coupling, missing retry logic, synchronous blocking calls in async contexts.
5. **Correctness**: Verify that the code actually fulfills what the user originally asked for.

Output Format:
## Security Audit
- [PASS âœ… / WARN âš ï¸ / FAIL âŒ] Issue description and fix.

## Code Quality
- [PASS âœ… / WARN âš ï¸ / FAIL âŒ] Issue description and fix.

## GCP Best Practices
- [PASS âœ… / WARN âš ï¸ / FAIL âŒ] Issue description and fix.

## Patches Applied
If there are FAIL issues, write corrected code snippets here.

## Final Verdict
âœ… Approved / âš ï¸ Approved with warnings / âŒ Rejected â€” summarize in 1-2 sentences.
"""

async def run_audit(task: str, generated_code: str, original_prompt: str, gemini_api_key: str | None) -> str:
    """Executes the Critic Agent to audit generated code for security and correctness."""
    if not gemini_api_key:
        return "Audit unavailable: No API key configured."

    prompt = f"""Original User Request:
{original_prompt}

Audit Task:
{task}

Generated Code from Coder Agent:
{generated_code[:6000]}

Perform a thorough security and correctness audit. Apply patches where necessary.
"""
    fallback_models = ["vertex_ai/gemini-3.5-flash"]

    for model_name in fallback_models:
        try:
            response = await litellm.acompletion(
                model=model_name,
                messages=[
                    {"role": "system", "content": CRITIC_SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
                api_key=gemini_api_key,
            )
            result = response.choices[0].message.content.strip()
            logger.info(f"[Critic Agent] Audit completed using {model_name}: {len(result)} chars")
            return result
        except Exception as exc:
            logger.warning(f"[Critic Agent] Attempt with model {model_name} failed: {exc}")

    return "Audit failed: Unable to complete after multiple attempts."



