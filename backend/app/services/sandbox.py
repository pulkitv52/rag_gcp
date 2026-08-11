import logging
import httpx
from app.core.config import get_settings

logger = logging.getLogger(__name__)


async def execute_in_sandbox(code: str, files: dict[str, str] = None) -> dict:
    """
    Sends a Python code block and optional input files to the isolated
    GCP Cloud Run executor sandbox service (rag-executor).
    Returns a dict with: stdout, stderr, exit_code, output_files.
    """
    settings = get_settings()
    url = f"{settings.executor_service_url.rstrip('/')}/api/execute"

    logger.info(f"[Sandbox] Invoking remote code executor at: {url}")
    payload = {
        "code": code,
        "files": files or {}
    }

    try:
        async with httpx.AsyncClient(timeout=25.0) as client:
            response = await client.post(url, json=payload)
            if response.status_code != 200:
                logger.error(f"[Sandbox] Service returned status code {response.status_code}: {response.text}")
                return {
                    "stdout": "",
                    "stderr": f"Error: Sandbox execution service returned HTTP {response.status_code}",
                    "exit_code": -1,
                    "output_files": {}
                }
            return response.json()
    except httpx.TimeoutException:
        logger.error("[Sandbox] Execution timed out waiting for service response.")
        return {
            "stdout": "",
            "stderr": "Error: Sandbox execution service timed out.",
            "exit_code": -1,
            "output_files": {}
        }
    except Exception as exc:
        logger.error(f"[Sandbox] Connection failed: {exc}")
        return {
            "stdout": "",
            "stderr": f"Error: Failed to connect to sandbox executor service: {exc}",
            "exit_code": -1,
            "output_files": {}
        }


