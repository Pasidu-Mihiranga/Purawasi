"""Scrape government KB sources into ``data/scraped/<service>.json`` (plan §8.3).

Reads service source URLs from ``config/services.yaml``. If a service has no
listed sources and Tavily is configured, it auto-discovers authoritative gov.lk
URLs. Output feeds ``scripts/ingest_to_qdrant.py``.

Usage:
    python -m scripts.scrape_gov_kb                 # all services
    python -m scripts.scrape_gov_kb --service passport --service nic
"""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

import yaml

from src.infrastructure.log import get_logger
from src.services.ingest_service.crawler import crawl_urls, discover_urls

log = get_logger(__name__)

ROOT = Path(__file__).resolve().parent.parent
SERVICES_YAML = ROOT / "config" / "services.yaml"
KB_SOURCES_YAML = ROOT / "config" / "kb_sources.yaml"
OUT_DIR = ROOT / "data" / "scraped"


async def scrape_global() -> dict:
    """Crawl the shared government portal list (config/kb_sources.yaml)."""
    if not KB_SOURCES_YAML.exists():
        return {"service": "global", "documents": []}
    config = yaml.safe_load(KB_SOURCES_YAML.read_text())
    urls = [s["url"] for s in config.get("global_sources", [])]
    docs = await crawl_urls(urls)
    return {
        "service": "global",
        "name": "Sri Lanka Government Portals",
        "documents": [
            {"url": d.url, "title": d.title, "text": d.text, "fetched_at": d.fetched_at}
            for d in docs
        ],
    }


async def scrape_service(service: dict) -> dict:
    sid = service["id"]
    urls = list(service.get("sources") or [])
    if not urls:
        log.info(f"No sources for '{sid}', attempting discovery…")
        urls = await discover_urls(service.get("name", sid))
    docs = await crawl_urls(urls)
    return {
        "service": sid,
        "name": service.get("name"),
        "department": service.get("department"),
        "documents": [{"url": d.url, "title": d.title, "text": d.text,
                       "fetched_at": d.fetched_at} for d in docs],
    }


async def main(selected: list[str] | None, global_only: bool = False) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    if global_only:
        result = await scrape_global()
        out = OUT_DIR / "global.json"
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2))
        log.info(f"Saved {len(result['documents'])} global docs → {out}")
        return
    config = yaml.safe_load(SERVICES_YAML.read_text())
    services = config["services"]
    if selected:
        services = [s for s in services if s["id"] in selected]
    for service in services:
        result = await scrape_service(service)
        out = OUT_DIR / f"{service['id']}.json"
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2))
        log.info(f"Saved {len(result['documents'])} docs → {out}")
    # Always refresh the shared portal crawl after per-service runs.
    global_result = await scrape_global()
    global_out = OUT_DIR / "global.json"
    global_out.write_text(json.dumps(global_result, ensure_ascii=False, indent=2))
    log.info(f"Saved {len(global_result['documents'])} global docs → {global_out}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--service", action="append", dest="services")
    parser.add_argument("--global", action="store_true", dest="global_only",
                        help="Crawl only the shared gov portal list")
    args = parser.parse_args()
    asyncio.run(main(args.services, global_only=args.global_only))
