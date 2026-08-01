"""Qdrant client + collection management for the three vector stores
(plan §8.1): ``government_kb``, ``user_memory``, ``cag_cache``.

When Qdrant is not configured the module exposes an in-memory fallback so the
RAG path remains testable locally without a cloud account.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

from src.infrastructure.config import settings
from src.infrastructure.log import get_logger

log = get_logger(__name__)


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[\w\u0d80-\u0dff\u0b80-\u0bff]+", (text or "").lower())


@dataclass
class ScoredPoint:
    id: str
    score: float
    payload: dict[str, Any]


@dataclass
class _InMemoryCollection:
    dim: int
    points: list[tuple[str, list[float], dict]] = field(default_factory=list)

    def upsert(self, vectors, payloads, ids):
        for vid, vec, pl in zip(ids, vectors, payloads, strict=False):
            self.points = [p for p in self.points if p[0] != vid]
            self.points.append((vid, vec, pl))

    def search(self, query: list[float], limit: int, flt: dict | None) -> list[ScoredPoint]:
        def cos(a, b):
            dot = sum(x * y for x, y in zip(a, b, strict=False))
            na = sum(x * x for x in a) ** 0.5 or 1.0
            nb = sum(y * y for y in b) ** 0.5 or 1.0
            return dot / (na * nb)

        scored = []
        for vid, vec, pl in self.points:
            if flt and not all(pl.get(k) == v for k, v in flt.items()):
                continue
            scored.append(ScoredPoint(id=vid, score=cos(query, vec), payload=pl))
        scored.sort(key=lambda p: p.score, reverse=True)
        return scored[:limit]


class QdrantStore:
    """Thin wrapper over qdrant-client with an in-memory fallback."""

    def __init__(self) -> None:
        self._client = None
        self._mem: dict[str, _InMemoryCollection] = {}
        if settings.has_qdrant():
            try:
                from qdrant_client import QdrantClient

                self._client = QdrantClient(
                    url=settings.qdrant_url, api_key=settings.qdrant_api_key or None, timeout=30
                )
                log.info("Connected to Qdrant")
            except Exception as exc:  # pragma: no cover
                log.warning(f"Qdrant unavailable, using in-memory store: {exc}")

    @property
    def is_remote(self) -> bool:
        return self._client is not None

    # Payload fields used as retrieval filters — need keyword indexes on remote Qdrant.
    _INDEXED_FIELDS = ("service", "district", "source", "office", "language")

    def ensure_collection(self, name: str, dim: int) -> None:
        if self._client is None:
            self._mem.setdefault(name, _InMemoryCollection(dim=dim))
            return
        from qdrant_client.models import Distance, PayloadSchemaType, VectorParams

        existing = {c.name for c in self._client.get_collections().collections}
        if name not in existing:
            self._client.create_collection(
                collection_name=name,
                vectors_config=VectorParams(size=dim, distance=Distance.COSINE),
            )
            log.info(f"Created Qdrant collection '{name}' (dim={dim})")

        # Ensure keyword payload indexes exist so service/district filters work.
        for fld in self._INDEXED_FIELDS:
            try:
                self._client.create_payload_index(
                    collection_name=name,
                    field_name=fld,
                    field_schema=PayloadSchemaType.KEYWORD,
                )
            except Exception:  # already exists / transient — safe to ignore
                pass

    def delete_by_source(self, name: str, source: str) -> None:
        """Delete all points with a given ``source`` payload (e.g. 'official').

        Lets a re-seed cleanly replace official content without touching
        community-contributed points in the same collection."""
        if self._client is None:
            col = self._mem.get(name)
            if col:
                col.points = [p for p in col.points if (p[2] or {}).get("source") != source]
            return
        from qdrant_client.models import FieldCondition, Filter, FilterSelector, MatchValue

        self._client.delete(
            collection_name=name,
            points_selector=FilterSelector(
                filter=Filter(must=[FieldCondition(key="source", match=MatchValue(value=source))])
            ),
        )

    def upsert(self, name: str, vectors, payloads, ids=None) -> list[str]:
        ids = ids or [str(uuid.uuid4()) for _ in vectors]
        if self._client is None:
            self._mem[name].upsert(vectors, payloads, ids)
            return ids
        from qdrant_client.models import PointStruct

        points = [
            PointStruct(id=i, vector=v, payload=p)
            for i, v, p in zip(ids, vectors, payloads, strict=False)
        ]
        self._client.upsert(collection_name=name, points=points)
        return ids

    def search(
        self, name: str, query: list[float], limit: int = 5, flt: dict | None = None
    ) -> list[ScoredPoint]:
        if self._client is None:
            coll = self._mem.get(name)
            return coll.search(query, limit, flt) if coll else []
        from qdrant_client.models import FieldCondition, Filter, MatchValue

        q_filter = None
        if flt:
            q_filter = Filter(
                must=[FieldCondition(key=k, match=MatchValue(value=v)) for k, v in flt.items()]
            )
        res = self._client.search(
            collection_name=name, query_vector=query, limit=limit, query_filter=q_filter
        )
        return [ScoredPoint(id=str(r.id), score=r.score, payload=r.payload or {}) for r in res]

    def lexical_search(
        self, name: str, query_text: str, limit: int = 5, flt: dict | None = None,
        field: str = "text",
    ) -> list[ScoredPoint]:
        """Token-overlap search used as a fallback when embeddings are stubbed
        (no API keys). Works on the in-memory store; for remote Qdrant it scrolls
        a bounded window of points."""
        q_tokens = {t for t in _tokenize(query_text) if len(t) > 1}
        if not q_tokens:
            return []

        def score_payload(pl: dict) -> float:
            text = (pl.get(field) or "") + " " + (pl.get("section_title") or "")
            normalized_query = " ".join(_tokenize(query_text))
            normalized_text = " ".join(_tokenize(text))
            doc_tokens = set(_tokenize(text))
            if not doc_tokens:
                return 0.0
            overlap = len(q_tokens & doc_tokens)
            recall = overlap / len(q_tokens)
            precision = overlap / len(doc_tokens)
            phrase_bonus = 0.15 if normalized_query in normalized_text else 0.0
            return min(1.0, 0.75 * recall + 0.25 * precision + phrase_bonus)

        rows: list[tuple[str, dict]] = []
        if self._client is None:
            coll = self._mem.get(name)
            if coll:
                rows = [(vid, pl) for vid, _v, pl in coll.points]
        else:
            try:
                points, _ = self._client.scroll(collection_name=name, limit=512, with_payload=True)
                rows = [(str(p.id), p.payload or {}) for p in points]
            except Exception:
                return []

        scored = []
        for vid, pl in rows:
            if flt and not all(pl.get(k) == v for k, v in flt.items()):
                continue
            s = score_payload(pl)
            if s > 0:
                scored.append(ScoredPoint(id=vid, score=s, payload=pl))
        scored.sort(key=lambda p: p.score, reverse=True)
        return scored[:limit]

    def count(self, name: str) -> int:
        if self._client is None:
            coll = self._mem.get(name)
            return len(coll.points) if coll else 0
        try:
            return self._client.count(collection_name=name).count
        except Exception:
            return 0


@lru_cache
def get_qdrant() -> QdrantStore:
    return QdrantStore()
