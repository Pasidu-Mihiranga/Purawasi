"""Document upload (OCR + validation) and form guidance endpoints (plan §14)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from src.api.deps import Identity, get_identity
from src.services.document_service.form_guidance import guidance_for
from src.services.document_service.processor import process_document

router = APIRouter(prefix="/documents", tags=["documents"])

_MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB
_ALLOWED_TYPES = {"image/png", "image/jpeg", "image/jpg", "image/webp", "application/pdf"}


@router.post("/upload")
async def upload(
    file: UploadFile = File(...),
    service: str | None = Form(default=None),
    expected_pages: int | None = Form(default=None),
    identity: Identity = Depends(get_identity),
):
    # Uploaded documents carry PII, so they need a real owner. The old fallback
    # filed every anonymous upload under a shared "guest" id, which pooled
    # unrelated visitors' documents into one bucket.
    if not identity.user_id:
        raise HTTPException(401, "Identify first.")
    content_type = (file.content_type or "").lower()
    if content_type not in _ALLOWED_TYPES:
        raise HTTPException(415, f"Unsupported file type: {content_type or 'unknown'}.")
    data = await file.read()
    if not data:
        raise HTTPException(400, "Empty file upload.")
    if len(data) > _MAX_UPLOAD_BYTES:
        raise HTTPException(413, "File too large (max 10 MB).")
    return await process_document(
        data,
        content_type=content_type,
        user_id=identity.user_id,
        service=service,
        expected_pages=expected_pages,
    )


@router.get("/form-guidance/{service}")
async def form_guidance(service: str):
    return {"service": service, "fields": guidance_for(service)}
