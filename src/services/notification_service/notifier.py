"""Notifications — in-app + email (plan §10, no SMS).

In-app notifications persist to the store and are polled by the NotificationCenter.
Email is sent via SMTP when configured; otherwise it's logged (dev mode).
"""

from __future__ import annotations

from src.infrastructure.config import settings
from src.infrastructure.db.store import get_store, now_ts
from src.infrastructure.log import get_logger

log = get_logger(__name__)

NOTIFICATIONS = "notifications"


async def notify(
    user_id: str, title: str, body: str, channel: str = "in_app",
    email: str | None = None, meta: dict | None = None,
) -> dict:
    store = get_store()
    row = await store.insert(NOTIFICATIONS, {
        "user_id": user_id, "title": title, "body": body,
        "read": False, "meta": meta or {}, "created_at": now_ts(),
    })
    if channel == "email" and email:
        send_email(email, title, body)
    return row


async def list_notifications(user_id: str, unread_only: bool = False) -> list[dict]:
    store = get_store()
    where: dict = {"user_id": user_id}
    if unread_only:
        where["read"] = False
    return await store.list(NOTIFICATIONS, where=where, order_by="created_at", desc=True)


async def mark_read(notification_id: str) -> None:
    store = get_store()
    await store.update(NOTIFICATIONS, notification_id, {"read": True})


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
