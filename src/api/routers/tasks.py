"""Citizen Action Center and owner-scoped task APIs."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field

from src.api.deps import Identity, get_identity
from src.services.citizen_service.tasks import (
    action_center,
    create_task,
    delete_task,
    get_track,
    instantiate_checklist,
    list_tasks,
    list_tracks,
    set_task_status,
    update_task,
)

router = APIRouter(prefix="/me", tags=["tasks"])


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=240)
    description: str = Field(default="", max_length=2000)
    service: str | None = Field(default=None, max_length=80)
    application_id: str | None = None
    checklist_item: str | None = Field(default=None, max_length=240)
    priority: str = Field(default="normal", pattern="^(low|normal|high)$")
    due_at: float | None = None
    district: str | None = None
    office: str | None = None
    parent_task_id: str | None = None
    kind: str = Field(default="custom", pattern="^(service_track|document|step|custom)$")
    target_date: float | None = None


class TaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=240)
    description: str | None = Field(default=None, max_length=2000)
    service: str | None = None
    priority: str | None = Field(default=None, pattern="^(low|normal|high)$")
    due_at: float | None = None
    district: str | None = None
    office: str | None = None
    target_date: float | None = None


def _user(identity: Identity) -> str:
    if not identity.user_id:
        raise HTTPException(401, "Identify first.")
    return identity.user_id


@router.get("/action-center")
async def get_action_center(identity: Identity = Depends(get_identity)):
    if not identity.user_id:
        return {
            "tasks": [], "open_task_count": 0, "applications": [],
            "pending_reminders": [], "unread_notifications": [], "next_actions": [],
        }
    return await action_center(identity.user_id)


@router.get("/tasks")
async def get_tasks(
    status: str | None = Query(default=None, pattern="^(open|completed)$"),
    service: str | None = None,
    identity: Identity = Depends(get_identity),
):
    if not identity.user_id:
        return []
    return await list_tasks(identity.user_id, status=status, service=service)


@router.post("/tasks")
async def add_task(body: TaskCreate, identity: Identity = Depends(get_identity)):
    try:
        return await create_task(_user(identity), **body.model_dump())
    except ValueError as exc:
        # Unknown parent or an attempt to nest three levels deep.
        raise HTTPException(400, str(exc)) from exc


@router.get("/tracks")
async def get_tracks(
    include_completed: bool = Query(default=True),
    identity: Identity = Depends(get_identity),
):
    """Service tracks with their checklist progress."""
    if not identity.user_id:
        return []
    return await list_tracks(identity.user_id, include_completed=include_completed)


@router.get("/tracks/{track_id}")
async def get_one_track(track_id: str, identity: Identity = Depends(get_identity)):
    """One track with its document checklist, journey steps, and next action."""
    row = await get_track(_user(identity), track_id)
    if not row:
        raise HTTPException(404, "Track not found")
    return row


@router.patch("/tasks/{task_id}")
async def edit_task(task_id: str, body: TaskUpdate, identity: Identity = Depends(get_identity)):
    row = await update_task(task_id, _user(identity), body.model_dump(exclude_unset=True))
    if not row:
        raise HTTPException(404, "Task not found")
    return row


@router.delete("/tasks/{task_id}", status_code=204)
async def remove_task(task_id: str, identity: Identity = Depends(get_identity)):
    if not await delete_task(task_id, _user(identity)):
        raise HTTPException(404, "Task not found")
    return Response(status_code=204)


@router.post("/tasks/{task_id}/complete")
async def complete_task(task_id: str, identity: Identity = Depends(get_identity)):
    row = await set_task_status(task_id, _user(identity), "completed")
    if not row:
        raise HTTPException(404, "Task not found")
    return row


@router.post("/tasks/{task_id}/reopen")
async def reopen_task(task_id: str, identity: Identity = Depends(get_identity)):
    row = await set_task_status(task_id, _user(identity), "open")
    if not row:
        raise HTTPException(404, "Task not found")
    return row


@router.post("/tasks/{task_id}/mark-missing")
async def mark_missing(
    task_id: str,
    district: str | None = None,
    identity: Identity = Depends(get_identity),
):
    """"I don't have this document" — spawn its own track when it is a service.

    Returns the nested track when the item is a known prerequisite (a birth
    certificate is a separate application, not something you just bring), or
    ``spawned: false`` when it is an ordinary document to fetch.
    """
    from src.services.citizen_service.prerequisites import spawn_prerequisite_track

    user_id = _user(identity)
    track = await spawn_prerequisite_track(user_id, task_id, district=district)
    if track is None:
        return {"spawned": False, "track": None}
    return {"spawned": True, "track": track}


@router.get("/services/{service}/plan")
async def service_plan(
    service: str,
    target_date: str | None = Query(default=None, description="ISO date, e.g. 2026-09-01"),
    identity: Identity = Depends(get_identity),
):
    """Realistic multi-service plan: prerequisite chain, critical path, start-by dates.

    Lead times are synthetic planning priors, not official processing
    guarantees; the payload says so in `provenance`.
    """
    from datetime import date as date_type

    from src.services.citizen_service import prerequisites as prereq_service

    plan = prereq_service.build_plan(service)
    nodes = prereq_service.flatten(plan)
    critical = prereq_service.critical_path_days(plan)

    parsed_target: date_type | None = None
    if target_date:
        try:
            parsed_target = date_type.fromisoformat(target_date)
        except ValueError as exc:
            raise HTTPException(400, "target_date must be an ISO date (YYYY-MM-DD)") from exc

    steps = []
    for node in nodes:
        entry = {
            "service": node.service,
            "item": node.item,
            "department": node.department,
            "lead_time_days": node.lead_time_days,
            "depth": node.depth,
        }
        if parsed_target:
            entry["start_by"] = prereq_service.start_by(
                parsed_target, node.lead_time_days
            ).isoformat()
        steps.append(entry)

    blocked = []
    if identity.user_id:
        blocked = await prereq_service.blocked_items(identity.user_id, service)

    return {
        "service": service,
        "critical_path_working_days": critical,
        "prerequisites": steps,
        "blocked_items": blocked,
        "target_date": parsed_target.isoformat() if parsed_target else None,
        "provenance": prereq_service.meta()["provenance"],
        "disclaimer": (
            "Lead times are planning estimates, not official processing times. "
            "Confirm current timelines with the relevant department."
        ),
    }


@router.post("/checklists/{service}/instantiate")
async def instantiate(
    service: str,
    district: str | None = None,
    application_id: str | None = None,
    target_date: float | None = None,
    include_steps: bool = Query(default=True),
    identity: Identity = Depends(get_identity),
):
    """Create (or top up) the service track and its checklist for this citizen."""
    return await instantiate_checklist(
        _user(identity), service,
        district=district, application_id=application_id,
        target_date=target_date, include_steps=include_steps,
    )
