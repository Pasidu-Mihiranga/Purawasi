"""Citizen utilities: service pack PDF + notifications (plan §14)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel

from src.api.deps import Identity, get_identity
from src.services.notification_service.notifier import (
    list_notifications,
    mark_read,
    notify,
)
from src.services.servicepack_service.generator import build_service_pack

router = APIRouter(tags=["utilities"])


class TranslateRequest(BaseModel):
    text: str
    target: str  # si | ta | en


@router.post("/translate")
async def translate(req: TranslateRequest, _: Identity = Depends(get_identity)):
    """Translate a block of text to si/ta/en for the whole-page translate toggle."""
    from src.services.chat_service.translate import translate_text

    target = req.target if req.target in {"si", "ta", "en"} else "en"
    translated = await translate_text(req.text or "", target)
    return {"text": translated, "target": target}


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
async def read_notification(notification_id: str, identity: Identity = Depends(get_identity)):
    if not identity.user_id:
        raise HTTPException(401, "Identify first.")
    if not await mark_read(notification_id, identity.user_id):
        raise HTTPException(404, "Notification not found")
    return {"ok": True}


@router.post("/notifications/test")
async def create_test_notification(identity: Identity = Depends(get_identity)):
    if not identity.user_id:
        return {"ok": False}
    row = await notify(identity.user_id, "Welcome to Purawasi",
                       "Your application updates will appear here.")
    return row
