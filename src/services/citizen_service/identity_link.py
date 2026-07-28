"""Explicit guest-to-Keycloak continuity for the prototype and migration path."""

from __future__ import annotations

from src.infrastructure.db.store import get_store, new_id, now_ts

_TABLES = (
    "chat_sessions", "st_turns", "citizens", "user_profiles", "applications",
    "notifications", "notification_outbox", "notification_preferences", "feedback",
    "service_interests", "service_reminders", "citizen_tasks", "task_events",
    "mem_facts", "mem_episodes", "mem_procedures", "memory_preferences",
    "documents", "sensitive_mappings", "analytics_events",
)


async def link_guest_to_keycloak(guest_user_id: str | None, keycloak_sub: str) -> bool:
    """Move a guest's owned rows once, returning whether a link was created.

    The operation is intentionally idempotent. It is only called when the
    request presents a signed Keycloak subject and an existing guest continuity
    ID; arbitrary callers cannot choose a privileged target identity.
    """
    if not guest_user_id or not guest_user_id.startswith("guest-") or not keycloak_sub:
        return False
    store = get_store()
    existing = await store.list("identity_links", where={"keycloak_sub": keycloak_sub}, limit=1)
    if existing:
        return False
    reverse = await store.list("identity_links", where={"guest_user_id": guest_user_id}, limit=1)
    if reverse:
        return False
    for table in _TABLES:
        rows = await store.list(table, where={"user_id": guest_user_id})
        for row in rows:
            await store.update(table, row["id"], {"user_id": keycloak_sub})
    await store.insert("identity_links", {
        "id": new_id(),
        "guest_user_id": guest_user_id,
        "keycloak_sub": keycloak_sub,
        "linked_at": now_ts(),
    })
    return True
