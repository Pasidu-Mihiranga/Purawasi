"""Citizen utilities: service pack PDF + notifications (plan §14)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response

from src.api.deps import Identity, get_identity
from src.services.notification_service.notifier import (
    list_notifications,
    mark_read,
    notify,
)
from src.services.servicepack_service.generator import build_service_pack

router = APIRouter(tags=["utilities"])


@router.get("/servicepack/{service}.pdf")
async def servicepack(service: str, district: str | None = Query(default=None)):
    pdf = await build_service_pack(service, district)
    is_pdf = pdf[:4] == b"%PDF"
    return Response(
        content=pdf,
        media_type="application/pdf" if is_pdf else "text/plain",
        headers={"Content-Disposition": f'attachment; filename="purawasi-{service}.pdf"'},
    )


@router.get("/notifications")
async def get_notifications(unread_only: bool = False,
                           identity: Identity = Depends(get_identity)):
    if not identity.user_id:
        return []
    return await list_notifications(identity.user_id, unread_only)


@router.post("/notifications/{notification_id}/read")
async def read_notification(notification_id: str):
    await mark_read(notification_id)
    return {"ok": True}


@router.post("/notifications/test")
async def create_test_notification(identity: Identity = Depends(get_identity)):
    if not identity.user_id:
        return {"ok": False}
    row = await notify(identity.user_id, "Welcome to Purawasi",
                       "Your application updates will appear here.")
    return row
