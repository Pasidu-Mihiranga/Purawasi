"""CAG — context-aware generation cache (plan §8.1).

KNN-1 lookup against cached frequent FAQ answers. A hit short-circuits the heavy
graph for instant, low-cost responses to passport/NIC/birth-cert FAQs.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.infrastructure.config import settings
from src.infrastructure.db.qdrant import get_qdrant
from src.infrastructure.llm.embeddings import get_kb_embedder
from src.infrastructure.log import get_logger

log = get_logger(__name__)

CAG_THRESHOLD = 0.92


@dataclass
class CagHit:
    answer: str
    question: str
    score: float
    service: str | None = None


def lookup(query: str, threshold: float = CAG_THRESHOLD) -> CagHit | None:
    qdrant = get_qdrant()
    embedder = get_kb_embedder()
    qvec = embedder.embed_query(query)
    points = qdrant.search(settings.qdrant_cag_collection, qvec, limit=1)
    if not points:
        return None
    top = points[0]
    if top.score < threshold:
        return None
    pl = top.payload
    log.info(f"CAG hit (score={top.score:.3f}) for '{query[:40]}'")
    return CagHit(
        answer=pl.get("answer", ""),
        question=pl.get("question", ""),
        score=top.score,
        service=pl.get("service"),
    )


def add_to_cache(question: str, answer: str, service: str | None = None) -> None:
    import uuid

    qdrant = get_qdrant()
    embedder = get_kb_embedder()
    qdrant.ensure_collection(settings.qdrant_cag_collection, embedder.dim)
    vec = embedder.embed_query(question)
    # Deterministic id per question so re-seeding FAQs upserts instead of duplicating.
    cid = str(uuid.uuid5(uuid.NAMESPACE_URL, f"cag|{question.strip().lower()}"))
    qdrant.upsert(
        settings.qdrant_cag_collection,
        [vec],
        [{"question": question, "answer": answer, "service": service}],
        ids=[cid],
    )
