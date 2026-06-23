"""Service interest tracking + scheduled reminders (plan §7, §10).

When a citizen searches a government service we record an interest row, allow
follow-up reminders (in-app / email), and feed demand signals into admin analytics.
"""

from __future__ import annotations

from src.infrastructure.db.store import get_store, now_ts
from src.infrastructure.log import get_logger
from src.services.analytics_service.aggregator import log_event
from src.services.notification_service.notifier import notify

log = get_logger(__name__)

INTERESTS = "service_interests"
REMINDERS = "service_reminders"


async def track_interest(
    user_id: str,
    service: str,
    *,
    district: str | None = None,
    office: str | None = None,
    session_id: str | None = None,
) -> dict:
    """Record or refresh a service the citizen is pursuing."""
    if not user_id or not service:
        return {}
    store = get_store()
    existing = await store.list(
        INTERESTS,
        where={"user_id": user_id, "service": service, "status": "active"},
    )
    if existing:
        row = existing[0]
        patch: dict = {"updated_at": now_ts()}
        if district:
            patch["district"] = district
        if office:
            patch["office"] = office
        if session_id:
            patch["session_id"] = session_id
        await store.update(INTERESTS, row["id"], patch)
        row = await store.get(INTERESTS, row["id"]) or row
    else:
        row = await store.insert(INTERESTS, {
            "user_id": user_id,
            "service": service,
            "district": district,
            "office": office,
            "session_id": session_id,
            "status": "active",
            "updated_at": now_ts(),
        })
        await log_event("service_search", service=service, district=district, meta={"user_id": user_id})
    return row


async def schedule_reminder(
    user_id: str,
    service: str,
    remind_at: float,
    *,
    title: str | None = None,
    body: str | None = None,
    interest_id: str | None = None,
    district: str | None = None,
    channel: str = "in_app",
) -> dict:
    store = get_store()
    default_title = title or f"Visit reminder: {service.replace('_', ' ')}"
    default_body = body or (
        f"Time to follow up on your {service.replace('_', ' ')} visit. "
        "We'll ask how it went at the office."
    )
    return await store.insert(REMINDERS, {
        "user_id": user_id,
        "interest_id": interest_id,
        "service": service,
        "district": district,
        "title": default_title,
        "body": default_body,
        "remind_at": remind_at,
        "channel": channel,
        "sent": False,
        "feedback_collected": False,
    })


async def list_interests(user_id: str) -> list[dict]:
    store = get_store()
    return await store.list(INTERESTS, where={"user_id": user_id}, order_by="updated_at", desc=True)


async def list_reminders(user_id: str, pending_only: bool = True) -> list[dict]:
    store = get_store()
    rows = await store.list(REMINDERS, where={"user_id": user_id}, order_by="remind_at", desc=False)
    if pending_only:
        rows = [r for r in rows if not r.get("sent")]
    return rows


async def list_feedback_due(user_id: str) -> list[dict]:
    """Reminders that fired — citizen should give post-visit feedback."""
    store = get_store()
    rows = await store.list(REMINDERS, where={"user_id": user_id})
    return [r for r in rows if r.get("sent") and not r.get("feedback_collected")]


async def mark_feedback_collected(reminder_id: str) -> dict | None:
    store = get_store()
    await store.update(REMINDERS, reminder_id, {"feedback_collected": True})
    return await store.get(REMINDERS, reminder_id)


async def process_due_reminders() -> int:
    """Send reminders whose ``remind_at`` has passed. Called by the Arq worker."""
    store = get_store()
    now = now_ts()
    rows = await store.list(REMINDERS, where={"sent": False})
    sent = 0
    for row in rows:
        if row.get("remind_at", 0) > now:
            continue
        svc = row.get("service", "service")
        svc_label = svc.replace("_", " ")
        await notify(
            row["user_id"],
            row.get("title") or f"How was your {svc_label} visit?",
            "Please share your experience at the government office — it helps improve services for everyone.",
            channel=row.get("channel", "in_app"),
            meta={
                "type": "feedback_request",
                "reminder_id": row["id"],
                "service": svc,
                "district": row.get("district"),
                "interest_id": row.get("interest_id"),
            },
        )
        await store.update(REMINDERS, row["id"], {"sent": True})
        await log_event("reminder_sent", service=row.get("service"), meta={"reminder_id": row["id"]})
        sent += 1
    if sent:
        log.info(f"Sent {sent} service reminder(s)")
    return sent
