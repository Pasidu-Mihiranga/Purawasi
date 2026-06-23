"""Service scheduling and reminders (plan §7, §14)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from src.api.deps import Identity, get_identity
from src.services.citizen_service.service_tracker import (
    list_feedback_due,
    list_interests,
    list_reminders,
    mark_feedback_collected,
    schedule_reminder,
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


@router.get("/services/feedback-due")
async def feedback_due(identity: Identity = Depends(get_identity)):
    if not identity.user_id:
        return []
    return await list_feedback_due(identity.user_id)


@router.post("/services/feedback-done")
async def feedback_done(body: FeedbackDoneIn, identity: Identity = Depends(get_identity)):
    if not identity.user_id:
        raise HTTPException(401, "Identify first.")
    row = await mark_feedback_collected(body.reminder_id)
    if not row:
        raise HTTPException(404, "Reminder not found")
    return row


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
