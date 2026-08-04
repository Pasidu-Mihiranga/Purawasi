"""Service scheduling and reminders (plan §7, §14)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from src.api.deps import Identity, get_identity
from src.services.citizen_service.service_tracker import (
    list_feedback_due,
    list_interests,
    list_reminders,
    mark_feedback_collected,
    schedule_reminder,
    snooze_reminder,
)

router = APIRouter(tags=["scheduling"])


class ReminderIn(BaseModel):
    service: str
    remind_at: float
    title: str | None = None
    body: str | None = None
    interest_id: str | None = None
    district: str | None = None
    channel: str = "in_app"


class FeedbackDoneIn(BaseModel):
    reminder_id: str


class SnoozeIn(BaseModel):
    reminder_id: str
    days: float = Field(default=1.0, gt=0, le=90)


@router.get("/services/feedback-due")
async def feedback_due(identity: Identity = Depends(get_identity)):
    if not identity.user_id:
        return []
    return await list_feedback_due(identity.user_id)


@router.post("/services/feedback-done")
async def feedback_done(body: FeedbackDoneIn, identity: Identity = Depends(get_identity)):
    if not identity.user_id:
        raise HTTPException(401, "Identify first.")
    row = await mark_feedback_collected(body.reminder_id, identity.user_id)
    if not row:
        raise HTTPException(404, "Reminder not found")
    return row


class VisitReportIn(BaseModel):
    service: str = Field(max_length=80)
    wait_minutes: int = Field(ge=1, le=480)
    district: str | None = Field(default=None, max_length=60)
    office: str | None = Field(default=None, max_length=160)
    visited_on: str | None = Field(default=None, max_length=10)
    arrival_time: str | None = Field(default=None, max_length=5)
    trips: int | None = Field(default=None, ge=1, le=20)
    outcome: str = Field(default="completed", pattern="^(completed|partial|turned_away)$")
    reminder_id: str | None = None


@router.post("/services/visit-report")
async def visit_report(body: VisitReportIn, identity: Identity = Depends(get_identity)):
    """Record what a real office visit was actually like.

    This is the loop that replaces the seeded planning prior with observed data:
    each report shifts the stored estimate, and once enough reports exist the
    service stops describing itself as an estimate.
    """
    from datetime import date as date_type

    from src.services.timing_service.estimator import record_observation

    if not identity.user_id:
        raise HTTPException(401, "Identify first.")

    weekday = None
    if body.visited_on:
        try:
            weekday = date_type.fromisoformat(body.visited_on).weekday()
        except ValueError as exc:
            raise HTTPException(400, "visited_on must be an ISO date (YYYY-MM-DD)") from exc

    try:
        row = await record_observation(
            identity.user_id,
            body.service,
            wait_minutes=body.wait_minutes,
            district=body.district,
            office=body.office,
            visited_on=body.visited_on,
            weekday=weekday,
            arrival_time=body.arrival_time,
            trips=body.trips,
            outcome=body.outcome,
            reminder_id=body.reminder_id,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    if body.reminder_id:
        await mark_feedback_collected(body.reminder_id, identity.user_id)
    return {"recorded": True, "observation_id": row["id"]}


@router.post("/services/reminders/snooze")
async def snooze(body: SnoozeIn, identity: Identity = Depends(get_identity)):
    """Push a reminder back instead of making the citizen dismiss it outright."""
    if not identity.user_id:
        raise HTTPException(401, "Identify first.")
    row = await snooze_reminder(body.reminder_id, identity.user_id, body.days)
    if not row:
        raise HTTPException(404, "Reminder not found")
    return row


@router.get("/services/reminders/types")
async def reminder_types():
    """The reminder categories a citizen can individually mute."""
    from src.services.notification_service.rules import ALL_TYPES

    return {"types": list(ALL_TYPES)}


@router.get("/services/interests")
async def my_interests(identity: Identity = Depends(get_identity)):
    if not identity.user_id:
        return []
    return await list_interests(identity.user_id)


@router.get("/services/reminders")
async def my_reminders(identity: Identity = Depends(get_identity)):
    if not identity.user_id:
        return []
    return await list_reminders(identity.user_id)


@router.post("/services/reminders")
async def create_reminder(body: ReminderIn, identity: Identity = Depends(get_identity)):
    if not identity.user_id:
        raise HTTPException(401, "Identify first (guest session).")
    return await schedule_reminder(
        identity.user_id,
        body.service,
        body.remind_at,
        title=body.title,
        body=body.body,
        interest_id=body.interest_id,
        district=body.district,
        channel=body.channel,
    )
