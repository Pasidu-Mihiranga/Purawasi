"""Memory stores (plan §8.2).

- Short-term: ring buffer over ``st_turns`` (per session).
- Long-term facts: ``mem_facts`` table + ``user_memory`` Qdrant collection
  (multilingual-e5-base, so SI/TA/EN map into one vector space, plan §6).
- Episodic: ``mem_episodes`` (session summaries).
- Procedural: ``mem_procedures`` (where a citizen is in a service journey).
"""

from __future__ import annotations

import asyncio
import re
import unicodedata

from src.infrastructure.config import settings
from src.infrastructure.db.qdrant import get_qdrant
from src.infrastructure.db.store import get_store, new_id, now_ts
from src.infrastructure.llm.embeddings import get_memory_embedder
from src.infrastructure.log import get_logger
from src.memory.schemas import Episode, Fact, Procedure

log = get_logger(__name__)

ST_RING_SIZE = 20
MEMORY_PREFERENCES = "memory_preferences"
DEFAULT_MEMORY_PREFERENCES = {"enabled": True}


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", text or "")).strip().casefold()


async def get_memory_preferences(user_id: str) -> dict:
    rows = await get_store().list(MEMORY_PREFERENCES, where={"user_id": user_id}, limit=1)
    result = {**DEFAULT_MEMORY_PREFERENCES, "user_id": user_id}
    if rows:
        result.update(rows[0])
    return result


async def memory_enabled(user_id: str) -> bool:
    return bool((await get_memory_preferences(user_id)).get("enabled", True))


async def set_memory_preferences(user_id: str, enabled: bool) -> dict:
    store = get_store()
    rows = await store.list(MEMORY_PREFERENCES, where={"user_id": user_id}, limit=1)
    patch = {"enabled": bool(enabled), "updated_at": now_ts()}
    if rows:
        await store.update(MEMORY_PREFERENCES, rows[0]["id"], patch)
    else:
        await store.insert(MEMORY_PREFERENCES, {
            "id": new_id(), "user_id": user_id, **patch, "created_at": now_ts(),
        })
    return await get_memory_preferences(user_id)


async def recent_turns(session_id: str, limit: int = ST_RING_SIZE) -> list[dict]:
    store = get_store()
    rows = await store.list("st_turns", where={"session_id": session_id},
                            order_by="created_at", desc=True)
    return list(reversed(rows[:limit]))


async def add_fact(fact: Fact) -> bool:
    if not await memory_enabled(fact.user_id):
        return False
    text = fact.text.strip()
    if not text:
        return False
    store = get_store()
    existing = await store.list("mem_facts", where={"user_id": fact.user_id})
    normalized = _normalize_text(text)
    if any(
        _normalize_text(row.get("text", "")) == normalized
        and row.get("kind", "fact") == fact.kind
        for row in existing
    ):
        return False
    await store.insert("mem_facts", {
        "id": fact.id, "user_id": fact.user_id, "text": text,
        "kind": fact.kind, "source": fact.source, "session_id": fact.session_id,
        "confidence": max(0.0, min(1.0, fact.confidence)), "created_at": fact.created_at,
    })
    # Vector index for semantic recall (e5-base / multilingual).
    try:
        embedder = get_memory_embedder()
        qdrant = get_qdrant()
        qdrant.ensure_collection(settings.qdrant_memory_collection, embedder.dim)
        vec = embedder.embed_documents([fact.text])[0]
        qdrant.upsert(
            settings.qdrant_memory_collection, [vec],
            [{"user_id": fact.user_id, "text": text, "kind": fact.kind,
              "source": fact.source, "session_id": fact.session_id,
              "confidence": fact.confidence, "created_at": fact.created_at}],
            ids=[fact.id],
        )
    except Exception as exc:  # pragma: no cover
        log.debug(f"Memory vector upsert skipped: {exc}")
    return True


async def search_facts(user_id: str, query: str, top_k: int = 4) -> list[dict]:
    if not await memory_enabled(user_id):
        return []

    def _search_points():
        embedder = get_memory_embedder()
        qdrant = get_qdrant()
        if embedder.is_stub:
            return qdrant.lexical_search(
                settings.qdrant_memory_collection, query, limit=top_k,
                flt={"user_id": user_id},
            )
        vec = embedder.embed_query(query)
        return qdrant.search(
            settings.qdrant_memory_collection, vec, limit=top_k,
            flt={"user_id": user_id},
        )

    try:
        # Model loading/downloads are synchronous inside sentence-transformers;
        # move them off the event loop and bound them for reliable SSE behavior.
        points = await asyncio.wait_for(
            asyncio.to_thread(_search_points),
            timeout=settings.model_call_timeout_seconds,
        )
        return [{"text": p.payload.get("text", ""), "kind": p.payload.get("kind"),
                 "source": p.payload.get("source", "conversation"),
                 "confidence": p.payload.get("confidence", 0.6), "score": p.score}
                for p in points]
    except Exception as exc:  # pragma: no cover
        log.debug(f"Memory search skipped: {exc}")
        return []


async def add_episode(ep: Episode) -> bool:
    if not await memory_enabled(ep.user_id):
        return False
    store = get_store()
    existing = await store.list(
        "mem_episodes", where={"user_id": ep.user_id, "session_id": ep.session_id}, limit=1
    )
    if existing and _normalize_text(existing[0].get("summary", "")) == _normalize_text(ep.summary):
        return False
    if existing:
        await store.update("mem_episodes", existing[0]["id"], {"summary": ep.summary})
        return True
    await store.insert("mem_episodes", {
        "id": ep.id, "user_id": ep.user_id, "session_id": ep.session_id,
        "summary": ep.summary, "created_at": ep.created_at,
    })
    return True


async def get_episodes(user_id: str, limit: int = 3) -> list[dict]:
    if not await memory_enabled(user_id):
        return []
    store = get_store()
    rows = await store.list("mem_episodes", where={"user_id": user_id},
                            order_by="created_at", desc=True)
    return rows[:limit]


async def upsert_procedure(proc: Procedure) -> bool:
    if not await memory_enabled(proc.user_id):
        return False
    store = get_store()
    existing = await store.list("mem_procedures",
                                where={"user_id": proc.user_id, "service": proc.service})
    if existing:
        await store.update("mem_procedures", existing[0]["id"],
                           {"step": proc.step, "status": proc.status, "updated_at": now_ts()})
    else:
        await store.insert("mem_procedures", {
            "id": proc.id, "user_id": proc.user_id, "service": proc.service,
            "step": proc.step, "status": proc.status, "created_at": proc.created_at,
        })
    return True


async def get_procedures(user_id: str) -> list[dict]:
    if not await memory_enabled(user_id):
        return []
    store = get_store()
    return await store.list("mem_procedures", where={"user_id": user_id})
