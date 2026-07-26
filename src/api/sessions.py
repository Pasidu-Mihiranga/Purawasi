"""Guest + claimed session management (plan §12).

A guest gets an ephemeral ``guest-<uuid>`` user_id on first contact. Sessions are
created lazily on the first chat message — not on guest bootstrap — to avoid a
sidebar full of empty "New conversation" rows.
"""

from __future__ import annotations

import uuid

from src.infrastructure.db.store import get_store, new_id, now_ts
from src.infrastructure.log import get_logger

log = get_logger(__name__)

SESSIONS_TABLE = "chat_sessions"


def new_guest_id() -> str:
    return f"guest-{uuid.uuid4()}"


def is_guest(user_id: str | None) -> bool:
    return bool(user_id) and user_id.startswith("guest-")


def new_user_id(user_id: str | None) -> str:
    return user_id or new_guest_id()


async def prune_empty_sessions(user_id: str) -> int:
    """Remove stale empty sessions (turn_count=0) for a cleaner sidebar.

    A 5-minute grace window protects a *just-created* session whose first message
    is still streaming (its assistant turn — and the turn_count bump — land after
    the session row exists). Without this, a sidebar refresh fired during the first
    message pruned the new chat mid-flight, so it never appeared in history."""
    store = get_store()
    rows = await store.list(SESSIONS_TABLE, where={"user_id": user_id})
    cutoff = now_ts() - 300
    empty = [
        r for r in rows
        if (r.get("turn_count") or 0) == 0 and (r.get("created_at") or 0) < cutoff
    ]
    removed = 0
    for row in empty:
        await store.delete(SESSIONS_TABLE, row["id"])
        removed += 1
    if removed:
        log.debug(f"Pruned {removed} empty session(s) for {user_id[:12]}")
    return removed


async def ensure_session(
    user_id: str | None, session_id: str | None, kind: str = "text"
) -> tuple[str, str]:
    """Return (user_id, session_id), creating a guest user and/or session if needed."""
    store = get_store()
    user_id = new_user_id(user_id)
    if session_id:
        existing = await store.get(SESSIONS_TABLE, session_id)
        if existing and existing.get("user_id") == user_id:
            return user_id, session_id
    sid = new_id() if kind == "text" else f"voice-{new_id()}"
    await store.insert(
        SESSIONS_TABLE,
        {
            "id": sid,
            "user_id": user_id,
            "title": "New conversation",
            "kind": kind,
            "turn_count": 0,
            "created_at": now_ts(),
        },
    )
    return user_id, sid


async def list_sessions(user_id: str, *, include_empty: bool = False) -> list[dict]:
    store = get_store()
    rows = await store.list(
        SESSIONS_TABLE, where={"user_id": user_id}, order_by="created_at", desc=True
    )
    if not include_empty:
        rows = [r for r in rows if (r.get("turn_count") or 0) > 0]
    return rows


async def bump_turns(session_id: str) -> int:
    store = get_store()
    s = await store.get(SESSIONS_TABLE, session_id)
    if not s:
        return 0
    count = (s.get("turn_count") or 0) + 1
    await store.update(SESSIONS_TABLE, session_id, {"turn_count": count})
    return count


async def set_title(session_id: str, title: str) -> None:
    store = get_store()
    await store.update(SESSIONS_TABLE, session_id, {"title": title})
