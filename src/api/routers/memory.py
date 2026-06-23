"""Memory inspection (plan §14) — own data only (RBAC)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from src.api.deps import Identity, get_identity
from src.infrastructure.db.store import get_store
from src.infrastructure.security.rbac import can_access_user_data
from src.memory.stores import get_procedures

router = APIRouter(prefix="/memory", tags=["memory"])


@router.get("/{user_id}")
async def get_memory(user_id: str, identity: Identity = Depends(get_identity)):
    if not can_access_user_data(identity.role, identity.user_id or "", user_id):
        raise HTTPException(status_code=403, detail="You can only view your own memory.")
    store = get_store()
    facts = await store.list("mem_facts", where={"user_id": user_id})
    episodes = await store.list("mem_episodes", where={"user_id": user_id})
    procedures = await get_procedures(user_id)
    return {
        "user_id": user_id,
        "facts": [{"text": f["text"], "kind": f.get("kind")} for f in facts],
        "episodes": [{"summary": e["summary"]} for e in episodes],
        "procedures": procedures,
    }
