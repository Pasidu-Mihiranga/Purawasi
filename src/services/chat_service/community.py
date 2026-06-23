"""Community Q&A layer (plan §5, §7) — practical real-world advice from Reddit /
citizen forums, kept clearly separate from official guidance."""

from __future__ import annotations

from dataclasses import dataclass

from src.infrastructure.config import settings
from src.infrastructure.log import get_logger

log = get_logger(__name__)

_COMMUNITY_DOMAINS = ["reddit.com", "quora.com", "elakiri.com", "lank's forums"]


@dataclass
class CommunityResult:
    title: str
    url: str
    content: str


def search_community(query: str, max_results: int = 3) -> list[CommunityResult]:
    if not settings.tavily_api_key:
        return []
    try:
        from tavily import TavilyClient

        client = TavilyClient(api_key=settings.tavily_api_key)
        res = client.search(
            query=f"{query} Sri Lanka experience reddit forum",
            max_results=max_results,
            search_depth="basic",
            include_domains=["reddit.com", "quora.com"],
        )
        return [
            CommunityResult(title=r.get("title", ""), url=r.get("url", ""),
                            content=r.get("content", ""))
            for r in res.get("results", [])
        ]
    except Exception as exc:  # pragma: no cover
        log.warning(f"Community search failed: {exc}")
        return []


def format_community(results: list[CommunityResult]) -> str:
    if not results:
        return ""
    blocks = [
        f"[COMMUNITY-ADVICE] {r.title} — {r.url}\n{r.content}" for r in results
    ]
    return "\n\n".join(blocks)
