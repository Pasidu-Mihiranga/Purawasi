"""Ingest scraped docs into the ``government_kb`` Qdrant collection (plan §8.3).

Reads ``data/scraped/*.json`` (produced by ``scrape_gov_kb.py``), runs the
hybrid-chunk → PII-mask → Gemini-embed → upsert pipeline.

Usage:
    python -m scripts.ingest_to_qdrant
    python -m scripts.ingest_to_qdrant --service passport
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from src.infrastructure.log import get_logger
from src.services.ingest_service.crawler import CrawledDoc
from src.services.ingest_service.pipeline import ingest_documents

log = get_logger(__name__)

ROOT = Path(__file__).resolve().parent.parent
SCRAPED_DIR = ROOT / "data" / "scraped"


def main(selected: list[str] | None) -> None:
    if not SCRAPED_DIR.exists():
        log.error(f"No scraped data at {SCRAPED_DIR}. Run scrape_gov_kb first.")
        return
    total = 0
    for path in sorted(SCRAPED_DIR.glob("*.json")):
        data = json.loads(path.read_text())
        if selected and data["service"] not in selected:
            continue
        docs = [
            CrawledDoc(url=d["url"], title=d["title"], text=d["text"], fetched_at=d["fetched_at"])
            for d in data.get("documents", [])
        ]
        if not docs:
            log.warning(f"No documents in {path.name}")
            continue
        n = ingest_documents(docs, service=data["service"], source="official")
        total += n
    log.info(f"Ingestion complete: {total} chunks")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--service", action="append", dest="services")
    args = parser.parse_args()
    main(args.services)
