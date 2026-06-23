"""Tavily-backed web research for real-time verification (plan §2, §17)."""

from __future__ import annotations

from dataclasses import dataclass

from src.infrastructure.config import settings
from src.infrastructure.log import get_logger

log = get_logger(__name__)


@dataclass
class WebResult:
    title: str
    url: str
    content: str


def search(query: str, max_results: int = 4) -> list[WebResult]:
    if not settings.tavily_api_key:
        return []
    try:
        from tavily import TavilyClient

        client = TavilyClient(api_key=settings.tavily_api_key)
        res = client.search(
            query=f"{query} Sri Lanka government",
            max_results=max_results,
            search_depth="basic",
        )
        return [
            WebResult(title=r.get("title", ""), url=r.get("url", ""), content=r.get("content", ""))
            for r in res.get("results", [])
        ]
    except Exception as exc:  # pragma: no cover
        log.warning(f"Tavily search failed: {exc}")
        return []


def format_web(results: list[WebResult]) -> str:
    if not results:
        return ""
    return "\n\n".join(f"[WEB] {r.title} — {r.url}\n{r.content}" for r in results)
