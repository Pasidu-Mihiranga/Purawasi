"""Applications + Journey Simulation (plan §5.2, §14).

Tracks a citizen's application through service stages and can simulate the
remaining journey from the base checklist's step sequence.
"""

from __future__ import annotations

from src.infrastructure.db.store import get_store, now_ts
from src.services.checklist_service.generator import base_checklist

APPLICATIONS = "applications"


async def create_application(user_id: str, service: str, district: str | None = None) -> dict:
    store = get_store()
    steps = base_checklist(service).get("journey", [])
    row = await store.insert(APPLICATIONS, {
        "user_id": user_id, "service": service, "district": district,
        "status": "started", "current_step": 0, "steps": steps, "created_at": now_ts(),
    })
    return row


async def list_applications(user_id: str) -> list[dict]:
    store = get_store()
    return await store.list(APPLICATIONS, where={"user_id": user_id},
                            order_by="created_at", desc=True)


async def get_status(application_id: str, user_id: str | None = None) -> dict | None:
    store = get_store()
    app = await store.get(APPLICATIONS, application_id)
    if not app or (user_id is not None and app.get("user_id") != user_id):
        return None
    steps = app.get("steps", [])
    idx = app.get("current_step", 0)
    return {
        "application_id": application_id,
        "service": app.get("service"),
        "status": app.get("status"),
        "current_step": idx,
        "current_step_label": steps[idx] if idx < len(steps) else "Completed",
        "steps": steps,
    }


async def simulate_journey(application_id: str, user_id: str | None = None) -> dict:
    """Return the full journey with remaining steps marked, for the timeline UI."""
    status = await get_status(application_id, user_id)
    if not status:
        return {"error": "application not found"}
    idx = status["current_step"]
    timeline = [
        {"step": s, "state": "done" if i < idx else ("current" if i == idx else "upcoming")}
        for i, s in enumerate(status["steps"])
    ]
    return {"application_id": application_id, "service": status["service"], "timeline": timeline}


async def advance(application_id: str, user_id: str | None = None) -> dict | None:
    store = get_store()
    app = await store.get(APPLICATIONS, application_id)
    if not app or (user_id is not None and app.get("user_id") != user_id):
        return None
    steps = app.get("steps", [])
    idx = min(app.get("current_step", 0) + 1, len(steps))
    status = "completed" if idx >= len(steps) else "in_progress"
    await store.update(APPLICATIONS, application_id, {"current_step": idx, "status": status})
    result = await get_status(application_id, user_id)
    try:
        from src.services.notification_service.notifier import notify

        label = result["current_step_label"] if result else ""
        await notify(app["user_id"], f"{app['service'].title()} update",
                     f"Next step: {label}" if status != "completed" else "Application completed!")
    except Exception:
        pass
    return result
