"""Notifications — in-app + email (plan §10, no SMS).

In-app notifications persist to the store and are polled by the NotificationCenter.
Email is sent via SMTP when configured; otherwise it's logged (dev mode).
"""

from __future__ import annotations

from typing import Any

from src.infrastructure.config import settings
from src.infrastructure.db.store import get_store, now_ts
from src.infrastructure.log import get_logger

log = get_logger(__name__)

NOTIFICATIONS = "notifications"


async def _record_event(event_type: str, user_id: str, *, key: str, meta: dict) -> None:
    """Keep notification lifecycle telemetry best-effort and non-blocking."""
    try:
        from src.services.analytics_service.aggregator import log_event

        await log_event(
            event_type, user_id=user_id, meta=meta, idempotency_key=key,
        )
    except Exception as exc:  # pragma: no cover - analytics must not block delivery
        log.warning(f"Notification analytics event skipped: {exc}")


async def notify(
    user_id: str, title: str, body: str, channel: str = "in_app",
    email: str | None = None, meta: dict | None = None,
    *, delivery_key: str | None = None,
) -> dict:
    if channel not in {"in_app", "email"}:
        raise ValueError(f"Unsupported notification channel: {channel}")
    store = get_store()
    if delivery_key:
        existing = await store.list(NOTIFICATIONS, where={"delivery_key": delivery_key}, limit=1)
        if existing:
            return existing[0]

    # Provider delivery must succeed before the outbox can be marked `sent`.
    # Persisting the in-app row first made SMTP failures look delivered because
    # `send_email()` intentionally returns False instead of raising.
    if channel == "email":
        if not email or not send_email(email, title, body):
            raise RuntimeError("email_delivery_failed")

    row = await store.insert(NOTIFICATIONS, {
        "user_id": user_id, "title": title, "body": body,
        "read": False, "meta": meta or {}, "delivery_key": delivery_key,
        "created_at": now_ts(),
    })
    await _record_event(
        "notification_created", user_id,
        key=f"notification-created:{row['id']}",
        meta={"notification_id": row["id"], "channel": channel},
    )
    return row


OUTBOX = "notification_outbox"


async def enqueue_notification(
    user_id: str,
    title: str,
    body: str,
    *,
    idempotency_key: str,
    channel: str = "in_app",
    email: str | None = None,
    meta: dict[str, Any] | None = None,
    scheduled_at: float | None = None,
) -> dict:
    """Create one durable delivery request, returning the existing request on retry."""
    store = get_store()
    existing = await store.list(OUTBOX, where={"idempotency_key": idempotency_key}, limit=1)
    if existing:
        return existing[0]
    return await store.insert(OUTBOX, {
        "idempotency_key": idempotency_key,
        "user_id": user_id,
        "title": title,
        "body": body,
        "channel": channel,
        "email": email,
        "meta": meta or {},
        "scheduled_at": scheduled_at if scheduled_at is not None else now_ts(),
        "status": "pending",
        "attempts": 0,
        "locked_at": None,
        "next_attempt_at": scheduled_at if scheduled_at is not None else now_ts(),
        "sent_at": None,
        "last_error": None,
    })


async def process_outbox(limit: int = 50) -> dict[str, int]:
    """Claim and deliver due notifications with bounded retries."""
    store = get_store()
    now = now_ts()
    pending = await store.list(OUTBOX, where={"status": "pending"}, order_by="scheduled_at", desc=False)
    processing = await store.list(OUTBOX, where={"status": "processing"}, order_by="locked_at", desc=False)
    candidates = [
        row for row in [*pending, *processing]
        if (row.get("next_attempt_at") or 0) <= now
        and (row.get("status") == "pending" or (row.get("locked_at") or 0) < now - 300)
    ][:limit]
    result = {"sent": 0, "retrying": 0, "dead": 0, "suppressed": 0, "waiting": 0, "claimed": 0}
    for row in candidates:
        from src.services.notification_service.preferences import delivery_decision

        decision, next_attempt = await delivery_decision(
            row["user_id"], row.get("channel", "in_app"), now
        )
        if decision == "suppress":
            await store.update(OUTBOX, row["id"], {"status": "suppressed", "last_error": "preference_disabled"})
            await _record_event(
                "notification_suppressed", row["user_id"],
                key=f"notification-suppressed:{row['id']}",
                meta={"outbox_id": row["id"], "channel": row.get("channel", "in_app")},
            )
            result["suppressed"] += 1
            continue
        if decision == "wait":
            await store.update(OUTBOX, row["id"], {"next_attempt_at": next_attempt})
            result["waiting"] += 1
            continue
        attempts = int(row.get("attempts") or 0) + 1
        claimed = await store.claim(
            OUTBOX,
            row["id"],
            row.get("status", "pending"),
            {"status": "processing", "attempts": attempts, "locked_at": now},
        )
        if not claimed:
            continue
        result["claimed"] += 1
        try:
            await notify(
                claimed["user_id"], claimed["title"], claimed["body"],
                claimed.get("channel", "in_app"), claimed.get("email"),
                claimed.get("meta"), delivery_key=claimed["idempotency_key"],
            )
            await store.update(OUTBOX, claimed["id"], {
                "status": "sent", "sent_at": now_ts(), "locked_at": None,
            })
            await _record_event(
                "notification_delivered", claimed["user_id"],
                key=f"notification-delivered:{claimed['id']}",
                meta={"outbox_id": claimed["id"], "channel": claimed.get("channel", "in_app")},
            )
            result["sent"] += 1
        except Exception as exc:  # pragma: no cover - provider-specific failure
            dead = attempts >= 5
            await store.update(OUTBOX, claimed["id"], {
                "status": "dead" if dead else "pending",
                "locked_at": None,
                "next_attempt_at": now_ts() + min(3600, 2**attempts * 30),
                "last_error": type(exc).__name__,
            })
            await _record_event(
                "notification_failed", claimed["user_id"],
                key=f"notification-failed:{claimed['id']}:{attempts}",
                meta={"outbox_id": claimed["id"], "attempts": attempts, "dead": dead},
            )
            result["dead" if dead else "retrying"] += 1
    return result


async def list_notifications(user_id: str, unread_only: bool = False) -> list[dict]:
    store = get_store()
    where: dict = {"user_id": user_id}
    if unread_only:
        where["read"] = False
    return await store.list(NOTIFICATIONS, where=where, order_by="created_at", desc=True)


async def mark_read(notification_id: str, user_id: str) -> bool:
    if not user_id:
        return False
    store = get_store()
    row = await store.get(NOTIFICATIONS, notification_id)
    if not row or row.get("user_id") != user_id:
        return False
    await store.update(NOTIFICATIONS, notification_id, {"read": True})
    await _record_event(
        "notification_read", user_id,
        key=f"notification-read:{notification_id}",
        meta={"notification_id": notification_id},
    )
    return True


def send_email(to: str, subject: str, body: str) -> bool:
    if not settings.smtp_host:
        log.info(f"[email:dev] to={to} subject={subject!r}")
        return False
    try:
        import smtplib
        from email.mime.text import MIMEText

        msg = MIMEText(body, "plain", "utf-8")
        msg["Subject"] = subject
        msg["From"] = settings.smtp_from
        msg["To"] = to
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port) as server:
            server.starttls()
            if settings.smtp_user:
                server.login(settings.smtp_user, settings.smtp_password or "")
            server.send_message(msg)
        log.info(f"Email sent to {to}")
        return True
    except Exception as exc:  # pragma: no cover
        log.warning(f"Email send failed: {exc}")
        return False
