"""Community enrichment endpoints (plan §7, §14)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from src.api.deps import Identity, get_identity
from src.api.schemas import EnrichmentReport
from src.infrastructure.security.admin_auth import require_admin
from src.services.checklist_service.enrichment import (
    list_pending,
    promote,
    reject,
    submit_report,
)

router = APIRouter(tags=["enrichment"])


@router.post("/enrichment")
async def create_enrichment(report: EnrichmentReport,
                            identity: Identity = Depends(get_identity)):
    return await submit_report(
        service=report.service,
        district=report.district,
        type_=report.type,
        description=report.description,
        office=report.office,
        reporter_user_id=report.reporter_user_id or identity.user_id,
    )


@router.get("/admin/enrichment")
async def review_queue(_admin: dict = Depends(require_admin)):
    return await list_pending()


@router.post("/admin/enrichment/{report_id}/promote")
async def promote_item(report_id: str, admin: dict = Depends(require_admin)):
    res = await promote(report_id, by=admin.get("sub", "admin"))
    if not res:
        raise HTTPException(404, "Report not found")
    return res


@router.post("/admin/enrichment/{report_id}/reject")
async def reject_item(report_id: str, admin: dict = Depends(require_admin)):
    res = await reject(report_id, by=admin.get("sub", "admin"))
    if not res:
        raise HTTPException(404, "Report not found")
    return res
