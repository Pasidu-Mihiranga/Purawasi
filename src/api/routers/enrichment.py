"""Community enrichment endpoints (plan §7, §14)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from src.api.deps import Identity, get_identity
from src.api.schemas import EnrichmentReport
from src.infrastructure.security.rbac import can_review_enrichment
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
async def review_queue(identity: Identity = Depends(get_identity)):
    if not can_review_enrichment(identity.role):
        raise HTTPException(403, "Officer/admin role required.")
    return await list_pending()


@router.post("/admin/enrichment/{report_id}/promote")
async def promote_item(report_id: str, identity: Identity = Depends(get_identity)):
    if not can_review_enrichment(identity.role):
        raise HTTPException(403, "Officer/admin role required.")
    res = await promote(report_id, by=identity.user_id or "admin")
    if not res:
        raise HTTPException(404, "Report not found")
    return res


@router.post("/admin/enrichment/{report_id}/reject")
async def reject_item(report_id: str, identity: Identity = Depends(get_identity)):
    if not can_review_enrichment(identity.role):
        raise HTTPException(403, "Officer/admin role required.")
    res = await reject(report_id, by=identity.user_id or "admin")
    if not res:
        raise HTTPException(404, "Report not found")
    return res
