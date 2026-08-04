"""Conversation slots — the few facts that genuinely change a service answer.

A slot is not general memory. It is a small, typed, enumerable answer to a
question the assistant asked ("is this a renewal or a lost document?") that
changes which checklist, fee, or office applies.

Consent: slots are durable personal data, so they persist to ``mem_facts`` only
when the citizen has memory enabled. With memory off they still work for the
current session (held in the session row) but are never written to long-term
storage.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.infrastructure.db.store import get_store, now_ts
from src.infrastructure.log import get_logger

log = get_logger(__name__)

SLOT_FACT_KIND = "slot"
SESSIONS = "chat_sessions"


@dataclass(frozen=True)
class SlotSpec:
    name: str
    values: tuple[str, ...]
    #  Slots that describe the person rather than this one errand are worth
    #  remembering across conversations; the rest are session-scoped.
    durable: bool = False


SLOTS: dict[str, SlotSpec] = {
    "district": SlotSpec("district", (), durable=True),
    "case_type": SlotSpec("case_type", ("first_time", "renewal", "lost", "damaged", "correction")),
    "urgency": SlotSpec("urgency", ("urgent", "normal")),
    "applicant_relation": SlotSpec("applicant_relation", ("self", "child", "parent", "other")),
    "mobility": SlotSpec("mobility", ("local_only", "can_travel"), durable=True),
    "digital_access": SlotSpec("digital_access", ("online_ok", "in_person_only"), durable=True),
}


def is_valid(name: str, value: str) -> bool:
    spec = SLOTS.get(name)
    if not spec:
        return False
    if not spec.values:  # free-form (district)
        return bool(value) and len(value) <= 60
    return value in spec.values


async def _memory_enabled(user_id: str) -> bool:
    try:
        from src.memory.stores import memory_enabled

        return await memory_enabled(user_id)
    except Exception:  # pragma: no cover - default to the private choice
        return False


async def get_slots(user_id: str, session_id: str) -> dict[str, str]:
    """Slots for this turn: durable facts overlaid with session answers."""
    out: dict[str, str] = {}
    store = get_store()
    if await _memory_enabled(user_id):
        try:
            rows = await store.list("mem_facts", where={"user_id": user_id, "kind": SLOT_FACT_KIND})
            for row in rows:
                name, _, value = (row.get("text") or "").partition("=")
                if is_valid(name.strip(), value.strip()):
                    out[name.strip()] = value.strip()
        except Exception as exc:  # pragma: no cover
            log.debug(f"slot recall skipped: {exc}")
    session = await store.get(SESSIONS, session_id)
    for name, value in ((session or {}).get("meta") or {}).get("slots", {}).items():
        if is_valid(name, value):
            out[name] = value
    return out


async def set_slot(user_id: str, session_id: str, name: str, value: str) -> bool:
    """Record one slot answer. Returns False for an unknown name/value."""
    if not is_valid(name, value):
        return False
    store = get_store()

    session = await store.get(SESSIONS, session_id)
    if session is not None:
        meta = dict(session.get("meta") or {})
        slots = dict(meta.get("slots") or {})
        slots[name] = value
        meta["slots"] = slots
        await store.update(SESSIONS, session_id, {"meta": meta})

    spec = SLOTS[name]
    if spec.durable and await _memory_enabled(user_id):
        text = f"{name}={value}"
        existing = await store.list("mem_facts", where={"user_id": user_id, "kind": SLOT_FACT_KIND})
        for row in existing:
            if (row.get("text") or "").startswith(f"{name}="):
                await store.update("mem_facts", row["id"], {"text": text})
                return True
        await store.insert("mem_facts", {
            "user_id": user_id,
            "text": text,
            "kind": SLOT_FACT_KIND,
            "source": "followup",
            "session_id": session_id,
            "confidence": 0.9,
            "created_at": now_ts(),
        })
    return True


async def mark_skipped(session_id: str, follow_up_id: str) -> None:
    """Remember a declined question so the citizen is never asked it twice."""
    store = get_store()
    session = await store.get(SESSIONS, session_id)
    if session is None:
        return
    meta = dict(session.get("meta") or {})
    skipped = set(meta.get("skipped_followups") or [])
    skipped.add(follow_up_id)
    meta["skipped_followups"] = sorted(skipped)
    await store.update(SESSIONS, session_id, {"meta": meta})


async def skipped_followups(session_id: str) -> set[str]:
    store = get_store()
    session = await store.get(SESSIONS, session_id)
    return set(((session or {}).get("meta") or {}).get("skipped_followups") or [])


async def asked_followups(session_id: str) -> set[str]:
    store = get_store()
    session = await store.get(SESSIONS, session_id)
    return set(((session or {}).get("meta") or {}).get("asked_followups") or [])


async def mark_asked(session_id: str, follow_up_id: str) -> None:
    store = get_store()
    session = await store.get(SESSIONS, session_id)
    if session is None:
        return
    meta = dict(session.get("meta") or {})
    asked = set(meta.get("asked_followups") or [])
    asked.add(follow_up_id)
    meta["asked_followups"] = sorted(asked)
    await store.update(SESSIONS, session_id, {"meta": meta})
