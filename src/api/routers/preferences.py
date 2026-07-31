"""Citizen notification preference API."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from src.api.deps import Identity, get_identity
from src.services.notification_service.preferences import get_preferences, save_preferences

router = APIRouter(prefix="/me", tags=["preferences"])


class NotificationPreferencesIn(BaseModel):
    locale: str | None = Field(default=None, pattern="^(si|ta|en)$")
    timezone: str | None = None
    quiet_start_minute: int | None = Field(default=None, ge=0, le=1439)
    quiet_end_minute: int | None = Field(default=None, ge=0, le=1439)
    channels: dict[str, bool] | None = None
    consent: bool | None = None


def _user(identity: Identity) -> str:
    if not identity.user_id:
        raise HTTPException(401, "Identify first.")
    return identity.user_id


@router.get("/notification-preferences")
async def read_preferences(identity: Identity = Depends(get_identity)):
    if not identity.user_id:
        return {"user_id": None}
    return await get_preferences(identity.user_id)


@router.put("/notification-preferences")
async def write_preferences(
    body: NotificationPreferencesIn,
    identity: Identity = Depends(get_identity),
):
    try:
        return await save_preferences(_user(identity), body.model_dump(exclude_none=True))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
