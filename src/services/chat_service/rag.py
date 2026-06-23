"""RAG over the ``government_kb`` Qdrant collection (plan §8.1).

Retrieval is service/district-filterable and returns scored chunks with the
metadata needed for citations and official-vs-community separation.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.infrastructure.config import settings
from src.infrastructure.db.qdrant import get_qdrant
from src.infrastructure.llm.embeddings import get_kb_embedder
from src.infrastructure.log import get_logger

log = get_logger(__name__)


@dataclass
class RetrievedChunk:
    text: str
    score: float
    source: str
    source_url: str
    section_title: str
    service: str | None = None
    district: str | None = None

    def citation(self) -> dict:
        return {
            "source": self.source,
            "source_url": self.source_url,
            "section_title": self.section_title,
            "service": self.service,
            "score": round(self.score, 3),
        }


def _rrf_fuse(*rankings, k: int = 60, weights=None):
    """Reciprocal Rank Fusion of several ranked point lists into one.

    Combines dense (semantic) and sparse (lexical) results so that chunks ranked
    highly by either signal surface, with agreement across both boosted. Returns
    points ordered by fused score, carrying a normalized score in [0, 1].
    """
    weights = weights or [1.0] * len(rankings)
    fused: dict = {}
    payloads: dict = {}
    for ranking, w in zip(rankings, weights, strict=False):
        for rank, p in enumerate(ranking):
            fused[p.id] = fused.get(p.id, 0.0) + w * (1.0 / (k + rank + 1))
            payloads[p.id] = p.payload
    ordered = sorted(fused.items(), key=lambda kv: kv[1], reverse=True)
    if not ordered:
        return []
    top = ordered[0][1] or 1.0
    from src.infrastructure.db.qdrant import ScoredPoint

    return [ScoredPoint(id=pid, score=score / top, payload=payloads[pid])
            for pid, score in ordered]


def retrieve(
    query: str,
    service: str | None = None,
    district: str | None = None,
    top_k: int | None = None,
    min_score: float = 0.2,
) -> list[RetrievedChunk]:
    qdrant = get_qdrant()
    embedder = get_kb_embedder()
    top_k = top_k or 6

    flt: dict = {}
    if service:
        flt["service"] = service
    # District filter is best-effort; we retry without it if nothing comes back.

    if embedder.is_stub:
        # No real embeddings (no API keys) → lexical fallback keeps demos useful.
        points = qdrant.lexical_search(
            settings.qdrant_kb_collection, query, limit=top_k, flt=flt or None
        )
        if not points and flt:
            points = qdrant.lexical_search(settings.qdrant_kb_collection, query, limit=top_k)
        min_score = 0.0
    else:
        # Hybrid retrieval: fuse dense (semantic) + sparse (lexical) via RRF so
        # both meaning and exact-term matches (form names, office codes) count.
        qvec = embedder.embed_query(query)
        pool = max(top_k + 4, 8)
        dense = qdrant.search(settings.qdrant_kb_collection, qvec, limit=pool, flt=flt or None)
        sparse = qdrant.lexical_search(
            settings.qdrant_kb_collection, query, limit=pool, flt=flt or None
        )
        if not dense and not sparse and flt:
            dense = qdrant.search(settings.qdrant_kb_collection, qvec, limit=pool)
            sparse = qdrant.lexical_search(settings.qdrant_kb_collection, query, limit=pool)
        points = _rrf_fuse(dense, sparse, weights=[1.0, 0.5])[:top_k]
        # RRF scores are normalized ranks, not cosine — relax the floor.
        min_score = min(min_score, 0.05)

    results = []
    for p in points:
        if p.score < min_score:
            continue
        pl = p.payload
        results.append(
            RetrievedChunk(
                text=pl.get("text", ""),
                score=p.score,
                source=pl.get("source", "official"),
                source_url=pl.get("source_url", ""),
                section_title=pl.get("section_title", ""),
                service=pl.get("service"),
                district=pl.get("district"),
            )
        )
    if district and results:
        d = district.lower()
        results.sort(
            key=lambda c: c.score
            + (0.2 if (c.district or "").lower() == d else 0)
            + (0.08 if d in c.text.lower() else 0),
            reverse=True,
        )
    log.debug(f"RAG retrieved {len(results)} chunks for query='{query[:50]}'")
    return results


def format_context(chunks: list[RetrievedChunk]) -> str:
    """Build a context block with explicit official/community tagging."""
    if not chunks:
        return ""
    blocks = []
    for i, c in enumerate(chunks, 1):
        tag = "OFFICIAL" if c.source == "official" else "COMMUNITY-REPORTED"
        head = f"[{i}] ({tag})"
        if c.section_title:
            head += f" {c.section_title}"
        if c.source_url:
            head += f" — {c.source_url}"
        blocks.append(f"{head}\n{c.text}")
    return "\n\n".join(blocks)
