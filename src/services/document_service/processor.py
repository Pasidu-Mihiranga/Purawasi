"""Document processing pipeline (plan §4): OCR → validation → field extraction
→ autofill suggestions. PII is detected and the masked text only is persisted;
the original↔masked mapping goes to the separate encrypted sensitive store."""

from __future__ import annotations

import asyncio

from src.infrastructure.db.store import get_store, new_id, now_ts
from src.infrastructure.security.crypto import encrypt
from src.infrastructure.security.pii_mask import mask_pii
from src.services.document_service.classify import detect_document_type
from src.services.document_service.extraction import detected_pii_summary, extract_fields
from src.services.document_service.form_guidance import autofill_suggestions
from src.services.document_service.ocr import ocr_bytes
from src.services.document_service.validation import validate_image, validate_pages


async def process_document(
    data: bytes,
    content_type: str,
    user_id: str,
    service: str | None = None,
    expected_pages: int | None = None,
) -> dict:
    # OCR (Tesseract/pdf2image) is CPU-bound and synchronous — run it off the
    # event loop so a large upload can't stall the whole API worker.
    ocr = await asyncio.to_thread(ocr_bytes, data, content_type)
    fields = extract_fields(ocr.text)
    pii = detected_pii_summary(ocr.text)

    # Detect what kind of document this is and link it to the KB service so the
    # citizen is pointed at the exact guidance (plan §4). If the caller didn't
    # specify a service, adopt the detected one for autofill/guidance.
    doc = detect_document_type(ocr.text, fields)
    if not service and doc.kb_service:
        service = doc.kb_service

    validation = validate_image(data) if not content_type.endswith("pdf") else {"quality": {}, "warnings": []}
    warnings = list(validation.get("warnings", []))
    warnings += validate_pages(ocr.pages, expected_pages)
    if ocr.engine == "unavailable":
        warnings.append("OCR engine not available on this server — text could not be read.")

    suggestions = autofill_suggestions(service, fields) if service else {}

    # Persist masked text + sensitive mapping separately (plan §9).
    document_id = new_id()
    masked = mask_pii(ocr.text)
    store = get_store()
    await store.insert("documents", {
        "id": document_id, "user_id": user_id, "service": service,
        "masked_text": masked.text, "pages": ocr.pages, "created_at": now_ts(),
    })
    if masked.mapping:
        await store.insert("sensitive_mappings", {
            "document_id": document_id, "user_id": user_id,
            "mapping": encrypt(str(masked.mapping)), "created_at": now_ts(),
        })

    return {
        "document_id": document_id,
        "document_type": doc.document_type,
        "document_label": doc.label,
        "kb_service": doc.kb_service,
        "detection_confidence": doc.confidence,
        "service": service,
        "extracted_fields": fields,
        "autofill": suggestions,
        "quality": validation.get("quality", {}),
        "pages": ocr.pages,
        "detected_pii": pii,
        "warnings": warnings,
    }
