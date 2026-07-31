"""Durable analytics envelope and source-of-truth regression tests."""

from src.infrastructure.db.store import get_store
from src.services.analytics_service.aggregator import bottlenecks, log_event, service_quality
from src.services.notification_service.notifier import enqueue_notification, notify, process_outbox


async def test_events_are_versioned_and_idempotent():
    key = "analytics-test:one"
    first = await log_event(
        "service_query",
        service="analytics_contract_service",
        district="Colombo",
        user_id="citizen-analytics-test",
        session_id="session-analytics-test",
        request_id="request-analytics-test",
        meta={"language": "si"},
        idempotency_key=key,
        occurred_at=100.0,
    )
    retry = await log_event(
        "service_query",
        service="analytics_contract_service",
        idempotency_key=key,
        occurred_at=200.0,
    )

    assert retry["id"] == first["id"]
    assert first["schema_version"] == 1
    assert first["source"] == "product"
    assert first["user_id"] == "citizen-analytics-test"
    rows = await get_store().list("analytics_events", where={"idempotency_key": key})
    assert len(rows) == 1


async def test_dashboard_demand_uses_query_events_not_every_event_type():
    service = "analytics_demand_contract_service"
    await log_event("service_query", service=service, district="Kandy")
    await log_event("task_created", service=service, district="Kandy")

    result = await bottlenecks()
    assert (service, 1) in result["top_services"]
    assert result["demand_events"] >= 1
    assert result["event_schema_version"] == 1
    assert result["data_mode"] in {"live", "demo"}

    quality = await service_quality()
    assert quality["demand_source"] == "analytics_events"
    assert quality["demand_event_count"] >= 1


async def test_notification_lifecycle_is_represented_in_durable_events():
    user_id = "citizen-notification-analytics-test"
    await notify(user_id, "Created", "In-app message")
    await enqueue_notification(
        user_id, "Queued", "Outbox message", idempotency_key="analytics-test:outbox",
    )
    result = await process_outbox()
    assert result["sent"] >= 1

    events = await get_store().list("analytics_events", where={"user_id": user_id})
    event_types = {row["event_type"] for row in events}
    assert "notification_created" in event_types
    assert "notification_delivered" in event_types
