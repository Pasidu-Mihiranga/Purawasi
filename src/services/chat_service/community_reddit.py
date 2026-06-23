"""Reddit community Q&A via public JSON endpoints (plan-improvements W7).

No API key required — uses Reddit's public ``search.json`` with a descriptive
User-Agent and a short TTL cache to stay friendly with rate limits. Results are
practical citizen experiences, kept clearly separate from official guidance.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

from src.infrastructure.log import get_logger

log = get_logger(__name__)

_UA = "Purawasi/1.0 (Sri Lanka government services assistant)"
_SUBREDDITS = ("srilanka", "TalesFromSriLanka")
_CACHE: dict[str, tuple[float, list]] = {}
_TTL = 600.0  # seconds


@dataclass
class CommunityResult:
    title: str
    url: str
    content: str
    score: int = 0


def _cache_get(key: str) -> list | None:
    hit = _CACHE.get(key)
    if hit and (time.time() - hit[0]) < _TTL:
        return hit[1]
    return None


def _fetch(subreddit: str, query: str, limit: int) -> list[CommunityResult]:
    try:
        import httpx

        url = f"https://www.reddit.com/r/{subreddit}/search.json"
        params = {
            "q": query,
            "restrict_sr": 1,
            "limit": limit,
            "sort": "relevance",
            "t": "all",
        }
        with httpx.Client(timeout=6.0, headers={"User-Agent": _UA}) as client:
            resp = client.get(url, params=params)
            resp.raise_for_status()
            data = resp.json()
        out: list[CommunityResult] = []
        for child in data.get("data", {}).get("children", []):
            d = child.get("data", {})
            body = (d.get("selftext") or "").strip() or d.get("title", "")
            out.append(
                CommunityResult(
                    title=d.get("title", "")[:160],
                    url="https://www.reddit.com" + d.get("permalink", ""),
                    content=body[:500],
                    score=int(d.get("score", 0)),
                )
            )
        return out
    except Exception as exc:  # pragma: no cover
        log.debug(f"Reddit fetch failed ({subreddit}): {exc}")
        return []


def _tavily_fallback(query: str, max_results: int) -> list[CommunityResult]:
    """Reddit blocks datacenter IPs for its public JSON; fall back to Tavily-indexed
    Reddit/forum content so community advice still works."""
    try:
        from src.services.chat_service.community import search_community

        return [
            CommunityResult(title=r.title, url=r.url, content=r.content, score=0)
            for r in search_community(query, max_results=max_results)
        ]
    except Exception as exc:  # pragma: no cover
        log.debug(f"Tavily community fallback failed: {exc}")
        return []


def search_reddit(query: str, max_results: int = 3) -> list[CommunityResult]:
    key = f"{query}|{max_results}"
    cached = _cache_get(key)
    if cached is not None:
        return cached
    results: list[CommunityResult] = []
    for sub in _SUBREDDITS:
        results += _fetch(sub, query, max_results)
        if len(results) >= max_results:
            break
    if not results:  # public JSON blocked → Tavily-indexed Reddit/forums
        results = _tavily_fallback(query, max_results)
    results.sort(key=lambda r: r.score, reverse=True)
    results = results[:max_results]
    _CACHE[key] = (time.time(), results)
    return results


def format_reddit(results: list[CommunityResult]) -> str:
    if not results:
        return ""
    return "\n\n".join(
        f"[COMMUNITY-ADVICE · Reddit] {r.title} — {r.url}\n{r.content}" for r in results
    )
