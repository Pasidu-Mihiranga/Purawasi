"""Ingestion pipeline (plan §8.3):

crawl → hybrid chunk → PII mask → Gemini embed → Qdrant ``government_kb``.

Each chunk is tagged with ``{service, district, office, section_title, source,
source_url, fetched_at, language}`` so retrieval can filter precisely and the
verification node can cite official-vs-community sources.
"""

from __future__ import annotations

import uuid

from src.infrastructure.config import settings
from src.infrastructure.db.qdrant import get_qdrant
from src.infrastructure.llm.embeddings import get_kb_embedder
from src.infrastructure.log import get_logger
from src.infrastructure.security.pii_mask import mask_pii
from src.services.ingest_service.chunkers import hybrid_chunk
from src.services.ingest_service.crawler import CrawledDoc

log = get_logger(__name__)


def ingest_documents(
    docs: list[CrawledDoc],
    service: str,
    district: str | None = None,
    office: str | None = None,
    source: str = "official",
    language: str = "en",
) -> int:
    """Chunk, mask, embed and upsert crawled docs. Returns chunk count."""
    qdrant = get_qdrant()
    embedder = get_kb_embedder()
    qdrant.ensure_collection(settings.qdrant_kb_collection, embedder.dim)

    texts: list[str] = []
    payloads: list[dict] = []
    ids: list[str] = []

    for doc in docs:
        base_md = {
            "service": service,
            "district": district,
            "office": office,
            "source": source,
            "source_url": doc.url,
            "fetched_at": doc.fetched_at,
            "language": language,
            "title": doc.title,
        }
        for chunk in hybrid_chunk(doc.text, base_md):
            masked = mask_pii(chunk.text)  # never embed raw PII
            texts.append(masked.text)
            payloads.append({**chunk.metadata, "text": masked.text})
            # Deterministic id from source + content so re-seeding/re-ingesting the
            # same document upserts in place instead of creating duplicate points.
            key = f"{source}|{service}|{doc.url}|{chunk.metadata.get('section_title', '')}|{masked.text}"
            ids.append(str(uuid.uuid5(uuid.NAMESPACE_URL, key)))

    if not texts:
        log.warning("No chunks produced for ingestion")
        return 0

    vectors = embedder.embed_documents(texts)
    qdrant.upsert(settings.qdrant_kb_collection, vectors, payloads, ids=ids)
    log.info(f"Ingested {len(texts)} chunks for service='{service}' source='{source}'")
    return len(texts)


def ingest_text(
    text: str,
    service: str,
    source_url: str = "manual",
    title: str = "manual entry",
    **md,
) -> int:
    """Ingest a single raw text blob (used by enrichment promotion)."""
    from datetime import UTC, datetime

    doc = CrawledDoc(
        url=source_url,
        title=title,
        text=text,
        fetched_at=datetime.now(UTC).isoformat().replace("+00:00", "Z"),
    )
    return ingest_documents([doc], service=service, **md)
