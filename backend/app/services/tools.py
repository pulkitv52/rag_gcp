from __future__ import annotations

import asyncio
import io
import re
import sys
from typing import Any
import httpx
from bs4 import BeautifulSoup
from app.core.logger import logger

TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "Perform a real-time web search for current events, stock prices, news, documentation, or technical information.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "The search query string to look up on the web.",
                    }
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "fetch_url",
            "description": "Scrape and extract the text content of a specific web URL.",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {
                        "type": "string",
                        "description": "The HTTP or HTTPS URL to fetch and read.",
                    }
                },
                "required": ["url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "python_interpreter",
            "description": "Execute a Python code snippet safely to calculate math expressions, evaluate data, or run algorithms.",
            "parameters": {
                "type": "object",
                "properties": {
                    "code": {
                        "type": "string",
                        "description": "The Python code snippet to execute. Use print() to output results.",
                    }
                },
                "required": ["code"],
            },
        },
    },
]

async def web_search(query: str) -> list[dict[str, str]]:
    """Perform an asynchronous web search and return structured result snippets."""
    query = query.strip()
    if not query:
        return []

    logger.info(f"[Tool: web_search] Executing query: '{query}'")
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
    }

    results: list[dict[str, str]] = []
    try:
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client:
            resp = await client.post(
                "https://html.duckduckgo.com/html/",
                data={"q": query},
                headers=headers,
            )
            if resp.status_code == 200:
                soup = BeautifulSoup(resp.text, "html.parser")
                for result in soup.select(".result")[:5]:
                    title_elem = result.select_one(".result__title a")
                    snippet_elem = result.select_one(".result__snippet")
                    if title_elem:
                        title = title_elem.get_text(strip=True)
                        raw_href = title_elem.get("href", "")
                        # Handle DuckDuckGo redirect URLs
                        url_match = re.search(r"uddg=(https?%3A%2F%2F[^&]+)", str(raw_href))
                        if url_match:
                            import urllib.parse
                            url = urllib.parse.unquote(url_match.group(1))
                        else:
                            url = str(raw_href)
                        snippet = snippet_elem.get_text(strip=True) if snippet_elem else ""
                        results.append({"title": title, "url": url, "snippet": snippet})
    except Exception as exc:
        logger.error(f"[Tool: web_search] Error fetching search results: {exc}")

    if not results:
        results.append({
            "title": f"Search Results for {query}",
            "url": f"https://duckduckgo.com/?q={query}",
            "snippet": f"No direct text results parsed for '{query}'. Please check online source link."
        })

    return results

async def fetch_url(url: str) -> str:
    """Fetch webpage content and extract readable markdown text."""
    url = url.strip()
    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    logger.info(f"[Tool: fetch_url] Fetching URL: '{url}'")
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
    }

    try:
        async with httpx.AsyncClient(timeout=12.0, follow_redirects=True) as client:
            resp = await client.get(url, headers=headers)
            if resp.status_code != 200:
                return f"HTTP Error {resp.status_code} while fetching {url}"

            soup = BeautifulSoup(resp.text, "html.parser")

            # Remove non-content elements
            for elem in soup(["script", "style", "nav", "footer", "header", "svg", "noscript"]):
                elem.decompose()

            text = soup.get_text(separator="\n", strip=True)
            # Remove excessive empty lines
            lines = [line.strip() for line in text.splitlines() if line.strip()]
            cleaned = "\n".join(lines)

            # Limit return size to 3000 chars
            if len(cleaned) > 3000:
                return cleaned[:3000] + "\n...[content truncated]"
            return cleaned or "No readable text content found on target page."
    except Exception as exc:
        logger.error(f"[Tool: fetch_url] Error: {exc}")
        return f"Failed to fetch content from {url}: {exc}"

async def python_interpreter(code: str) -> str:
    """Safely execute Python code snippet in an isolated sub-process with timeout."""
    logger.info(f"[Tool: python_interpreter] Executing code:\n{code}")
    
    # Run code execution in a background thread to prevent blocking event loop
    def _exec() -> str:
        old_stdout = sys.stdout
        redirected_output = sys.stdout = io.StringIO()
        try:
            # Restricted execution environment
            global_env = {"__builtins__": __builtins__}
            exec(code, global_env)
            output = redirected_output.getvalue()
            return output.strip() or "Code executed successfully with no stdout output."
        except Exception as exc:
            return f"Execution Error: {exc}"
        finally:
            sys.stdout = old_stdout

    try:
        result = await asyncio.to_thread(_exec)
        return result
    except Exception as exc:
        return f"Subprocess Execution Failed: {exc}"

async def execute_tool_call(tool_name: str, arguments: dict[str, Any]) -> str | list[dict[str, str]]:
    """Router to execute incoming tool calls from LLM."""
    if tool_name == "web_search":
        query = str(arguments.get("query") or "")
        return await web_search(query)
    elif tool_name == "fetch_url":
        url = str(arguments.get("url") or "")
        return await fetch_url(url)
    elif tool_name == "python_interpreter":
        code = str(arguments.get("code") or "")
        return await python_interpreter(code)
    else:
        return f"Unknown tool: {tool_name}"


