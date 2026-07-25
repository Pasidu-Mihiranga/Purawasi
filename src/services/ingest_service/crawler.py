"""Government KB crawler (plan §8.3).

Fetches government portal pages and extracts clean main-content text via
trafilatura (preferred) with a BeautifulSoup fallback. Also supports an optional
Tavily search to discover authoritative URLs for a service when none are listed.
"""

from __future__ import annotations

from dataclasses import dataclass

import httpx

from src.infrastructure.config import settings
from src.infrastructure.log import get_logger

log = get_logger(__name__)

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (compatible; PurawasiBot/0.1; +https://purawasi.lk) "
        "civic-knowledge-indexer"
    )
}


@dataclass
class CrawledDoc:
    url: str
    title: str
    text: str
    fetched_at: str


def _extract(html: str, url: str) -> tuple[str, str]:
    title = ""
    text = ""
    try:
        import trafilatura

        text = trafilatura.extract(html, include_comments=False, include_tables=True) or ""
        meta = trafilatura.extract_metadata(html)
        if meta and meta.title:
            title = meta.title
    except Exception as exc:  # pragma: no cover
        log.debug(f"trafilatura failed for {url}: {exc}")
    if not text:
        try:
            from bs4 import BeautifulSoup

            soup = BeautifulSoup(html, "html.parser")
            for tag in soup(["script", "style", "nav", "footer", "header"]):
                tag.decompose()
            if soup.title:
                title = title or soup.title.get_text(strip=True)
            text = "\n".join(
                line.strip()
                for line in soup.get_text("\n").splitlines()
                if line.strip()
            )
        except Exception as exc:  # pragma: no cover
            log.warning(f"BeautifulSoup failed for {url}: {exc}")
    return title, text


async def fetch_url(url: str, client: httpx.AsyncClient) -> CrawledDoc | None:
    from datetime import UTC, datetime

    try:
        resp = await client.get(url, headers=_HEADERS, follow_redirects=True, timeout=30)
        resp.raise_for_status()
    except Exception as exc:
        log.warning(f"Fetch failed {url}: {exc}")
        return None
    title, text = _extract(resp.text, url)
    if not text or len(text) < 80:
        log.warning(f"Empty/short extraction for {url}")
        return None
    return CrawledDoc(
        url=url,
        title=title or url,
        text=text,
        fetched_at=datetime.now(UTC).isoformat().replace("+00:00", "Z"),
    )


async def crawl_urls(urls: list[str]) -> list[CrawledDoc]:
    docs: list[CrawledDoc] = []
    async with httpx.AsyncClient() as client:
        for url in urls:
            doc = await fetch_url(url, client)
            if doc:
                docs.append(doc)
                log.info(f"Crawled {url} ({len(doc.text)} chars)")
    return docs


async def discover_urls(query: str, max_results: int = 5) -> list[str]:
    """Use Tavily to find authoritative gov URLs for a service (optional)."""
    if not settings.tavily_api_key:
        return []
    try:
        from tavily import TavilyClient

        client = TavilyClient(api_key=settings.tavily_api_key)
        res = client.search(
            query=f"{query} Sri Lanka government official site:gov.lk",
            max_results=max_results,
            search_depth="advanced",
        )
        return [r["url"] for r in res.get("results", [])]
    except Exception as exc:  # pragma: no cover
        log.warning(f"Tavily discovery failed: {exc}")
        return []
