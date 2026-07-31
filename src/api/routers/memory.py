"""Memory inspection (plan §14) — own data only (RBAC)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from src.api.deps import Identity, get_identity
from src.infrastructure.db.store import get_store
from src.infrastructure.security.rbac import can_access_user_data
from src.memory.stores import (
    get_memory_preferences,
    get_procedures,
    set_memory_preferences,
)

router = APIRouter(prefix="/memory", tags=["memory"])


class MemoryPreferencesIn(BaseModel):
    enabled: bool


def _owner(identity: Identity) -> str:
    if not identity.user_id:
        raise HTTPException(status_code=401, detail="Identify first.")
    return identity.user_id


@router.get("/preferences")
async def read_memory_preferences(identity: Identity = Depends(get_identity)):
    return await get_memory_preferences(_owner(identity))


@router.put("/preferences")
async def write_memory_preferences(
    body: MemoryPreferencesIn,
    identity: Identity = Depends(get_identity),
):
    return await set_memory_preferences(_owner(identity), body.enabled)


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
        "facts": [
            {
                "text": f["text"],
                "kind": f.get("kind"),
                "source": f.get("source", "legacy"),
                "session_id": f.get("session_id"),
                "confidence": f.get("confidence", 0.6),
            }
            for f in facts
        ],
        "episodes": [{"summary": e["summary"]} for e in episodes],
        "procedures": procedures,
    }
