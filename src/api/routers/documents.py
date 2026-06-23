"""Document upload (OCR + validation) and form guidance endpoints (plan §14)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, UploadFile

from src.api.deps import Identity, get_identity
from src.services.document_service.form_guidance import guidance_for
from src.services.document_service.processor import process_document

router = APIRouter(prefix="/documents", tags=["documents"])


@router.post("/upload")
async def upload(
    file: UploadFile = File(...),
    service: str | None = Form(default=None),
    expected_pages: int | None = Form(default=None),
    identity: Identity = Depends(get_identity),
):
    data = await file.read()
    return await process_document(
        data,
        content_type=file.content_type or "",
        user_id=identity.user_id or "guest",
        service=service,
        expected_pages=expected_pages,
    )


@router.get("/form-guidance/{service}")
async def form_guidance(service: str):
    return {"service": service, "fields": guidance_for(service)}
