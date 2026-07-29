"""Applications + journey simulation endpoints (plan §14)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from src.api.deps import Identity, get_identity
from src.services.citizen_service.applications import (
    advance,
    create_application,
    get_status,
    list_applications,
    simulate_journey,
)

router = APIRouter(prefix="/applications", tags=["applications"])


@router.post("")
async def create(service: str, district: str | None = None,
                 identity: Identity = Depends(get_identity)):
    if not identity.user_id:
        raise HTTPException(401, "Identify first (guest session).")
    return await create_application(identity.user_id, service, district)


@router.get("")
async def my_applications(identity: Identity = Depends(get_identity)):
    if not identity.user_id:
        return []
    return await list_applications(identity.user_id)


@router.get("/{application_id}/status")
async def status(application_id: str, identity: Identity = Depends(get_identity)):
    if not identity.user_id:
        raise HTTPException(401, "Identify first.")
    s = await get_status(application_id, identity.user_id)
    if not s:
        raise HTTPException(404, "Application not found")
    return s


@router.post("/{application_id}/journey")
async def journey(application_id: str, identity: Identity = Depends(get_identity)):
    if not identity.user_id:
        raise HTTPException(401, "Identify first.")
    result = await simulate_journey(application_id, identity.user_id)
    if result.get("error"):
        raise HTTPException(404, "Application not found")
    return result


@router.post("/{application_id}/advance")
async def advance_step(application_id: str, identity: Identity = Depends(get_identity)):
    if not identity.user_id:
        raise HTTPException(401, "Identify first.")
    s = await advance(application_id, identity.user_id)
    if not s:
        raise HTTPException(404, "Application not found")
    return s
