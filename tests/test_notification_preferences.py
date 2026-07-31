"""Notification preference and quiet-hour policy tests."""

from datetime import UTC, datetime


def _session(client):
    data = client.post("/citizens/guest").json()
    return {"Authorization": f"Bearer {data['token']}"}


def test_notification_preferences_are_owner_scoped_and_validated(client):
    headers = _session(client)
    assert client.put(
        "/me/notification-preferences",
        json={"timezone": "Not/AZone"},
    ).status_code == 401

    defaults = client.get("/me/notification-preferences", headers=headers).json()
    assert defaults["timezone"] == "Asia/Colombo"
    assert defaults["channels"]["in_app"] is True

    updated = client.put(
        "/me/notification-preferences",
        json={
            "locale": "si",
            "timezone": "Asia/Colombo",
            "quiet_start_minute": 22 * 60,
            "quiet_end_minute": 7 * 60,
            "channels": {"in_app": True, "email": True, "push": True},
        },
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["locale"] == "si"
    assert updated.json()["channels"] == {"in_app": True, "email": True, "push": False}


def test_quiet_hours_delay_external_delivery_and_allow_in_app():
    import asyncio

    from src.services.notification_service.preferences import delivery_decision, save_preferences

    user_id = "quiet-hours-user"
    asyncio.run(save_preferences(user_id, {
        "timezone": "Asia/Colombo",
        "quiet_start_minute": 22 * 60,
        "quiet_end_minute": 7 * 60,
        "channels": {"email": True},
    }))
    during_quiet = datetime(2026, 7, 24, 17, 0, tzinfo=UTC).timestamp()
    decision, retry_at = asyncio.run(delivery_decision(user_id, "email", during_quiet))
    assert decision == "wait"
    assert retry_at and retry_at > during_quiet

    decision, retry_at = asyncio.run(delivery_decision(user_id, "in_app", during_quiet))
    assert decision == "deliver"
    assert retry_at is None
