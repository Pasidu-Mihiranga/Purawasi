"""Notification outbox idempotency and reminder delivery tests."""


async def test_due_reminder_delivers_once_through_outbox():
    from src.services.citizen_service.service_tracker import (
        process_due_reminders,
        schedule_reminder,
    )
    from src.services.notification_service.notifier import list_notifications

    user_id = "outbox-owner"
    reminder = await schedule_reminder(user_id, "passport", 0)

    assert await process_due_reminders() == 1
    first = await list_notifications(user_id)
    assert len([row for row in first if row.get("delivery_key") == f"reminder:{reminder['id']}"]) == 1

    # The reminder is marked sent only after its outbox delivery succeeds.
    assert await process_due_reminders() == 0
    second = await list_notifications(user_id)
    assert len([row for row in second if row.get("delivery_key") == f"reminder:{reminder['id']}"]) == 1


async def test_outbox_enqueue_is_idempotent():
    from src.services.notification_service.notifier import (
        enqueue_notification,
        process_outbox,
    )

    first = await enqueue_notification(
        "outbox-owner-2", "One", "Body", idempotency_key="test:one"
    )
    duplicate = await enqueue_notification(
        "outbox-owner-2", "Changed", "Should not duplicate", idempotency_key="test:one"
    )
    assert duplicate["id"] == first["id"]

    result = await process_outbox()
    assert result["sent"] >= 1
    assert (await process_outbox())["sent"] == 0


async def test_email_failure_is_not_recorded_as_delivered(monkeypatch):
    from src.infrastructure.db.store import get_store
    from src.services.notification_service import notifier
    from src.services.notification_service.notifier import enqueue_notification, process_outbox
    from src.services.notification_service.preferences import save_preferences

    monkeypatch.setattr(notifier, "send_email", lambda *_args, **_kwargs: False)
    await save_preferences(
        "email-owner",
        {"channels": {"email": True}, "quiet_start_minute": 0, "quiet_end_minute": 0},
    )
    item = await enqueue_notification(
        "email-owner", "Update", "The provider is unavailable.",
        idempotency_key="email:provider-failure", channel="email", email="citizen@example.com",
    )

    result = await process_outbox()
    stored = await get_store().get("notification_outbox", item["id"])
    notifications = await get_store().list(
        "notifications", where={"delivery_key": "email:provider-failure"}
    )

    assert result["sent"] == 0
    assert result["retrying"] == 1
    assert stored and stored["status"] == "pending"
    assert stored["last_error"] == "RuntimeError"
    assert notifications == []
