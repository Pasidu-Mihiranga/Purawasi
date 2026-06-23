"""Memory stores (plan §8.2).

- Short-term: ring buffer over ``st_turns`` (per session).
- Long-term facts: ``mem_facts`` table + ``user_memory`` Qdrant collection
  (multilingual-e5-base, so SI/TA/EN map into one vector space, plan §6).
- Episodic: ``mem_episodes`` (session summaries).
- Procedural: ``mem_procedures`` (where a citizen is in a service journey).
"""

from __future__ import annotations

from src.infrastructure.config import settings
from src.infrastructure.db.qdrant import get_qdrant
from src.infrastructure.db.store import get_store, now_ts
from src.infrastructure.llm.embeddings import get_memory_embedder
from src.infrastructure.log import get_logger
from src.memory.schemas import Episode, Fact, Procedure

log = get_logger(__name__)

ST_RING_SIZE = 20


async def recent_turns(session_id: str, limit: int = ST_RING_SIZE) -> list[dict]:
    store = get_store()
    rows = await store.list("st_turns", where={"session_id": session_id},
                            order_by="created_at", desc=True)
    return list(reversed(rows[:limit]))


async def add_fact(fact: Fact) -> None:
    store = get_store()
    await store.insert("mem_facts", {
        "id": fact.id, "user_id": fact.user_id, "text": fact.text,
        "kind": fact.kind, "created_at": fact.created_at,
    })
    # Vector index for semantic recall (e5-base / multilingual).
    try:
        embedder = get_memory_embedder()
        qdrant = get_qdrant()
        qdrant.ensure_collection(settings.qdrant_memory_collection, embedder.dim)
        vec = embedder.embed_documents([fact.text])[0]
        qdrant.upsert(
            settings.qdrant_memory_collection, [vec],
            [{"user_id": fact.user_id, "text": fact.text, "kind": fact.kind}],
            ids=[fact.id],
        )
    except Exception as exc:  # pragma: no cover
        log.debug(f"Memory vector upsert skipped: {exc}")


async def search_facts(user_id: str, query: str, top_k: int = 4) -> list[dict]:
    embedder = get_memory_embedder()
    qdrant = get_qdrant()
    try:
        if embedder.is_stub:
            points = qdrant.lexical_search(
                settings.qdrant_memory_collection, query, limit=top_k,
                flt={"user_id": user_id},
            )
        else:
            vec = embedder.embed_query(query)
            points = qdrant.search(
                settings.qdrant_memory_collection, vec, limit=top_k,
                flt={"user_id": user_id},
            )
        return [{"text": p.payload.get("text", ""), "kind": p.payload.get("kind")}
                for p in points]
    except Exception as exc:  # pragma: no cover
        log.debug(f"Memory search skipped: {exc}")
        return []


async def add_episode(ep: Episode) -> None:
    store = get_store()
    await store.insert("mem_episodes", {
        "id": ep.id, "user_id": ep.user_id, "session_id": ep.session_id,
        "summary": ep.summary, "created_at": ep.created_at,
    })


async def get_episodes(user_id: str, limit: int = 3) -> list[dict]:
    store = get_store()
    rows = await store.list("mem_episodes", where={"user_id": user_id},
                            order_by="created_at", desc=True)
    return rows[:limit]


async def upsert_procedure(proc: Procedure) -> None:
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


async def get_procedures(user_id: str) -> list[dict]:
    store = get_store()
    return await store.list("mem_procedures", where={"user_id": user_id})
