"""Institution analytics + feedback endpoints (plan §14). RBAC: officer/admin."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from src.api.deps import Identity, get_identity
from src.infrastructure.security.rbac import can_view_analytics
from src.services.analytics_service.aggregator import (
    bottlenecks,
    feedback_insights,
    service_quality,
    submit_feedback,
)

router = APIRouter(tags=["analytics"])


class FeedbackIn(BaseModel):
    service: str | None = None
    rating: int
    comment: str = ""
    district: str | None = None
    office: str | None = None
    officer: str | None = None
    issue_type: str = "general"
    session_id: str | None = None
    interest_id: str | None = None


@router.post("/feedback")
async def post_feedback(fb: FeedbackIn, identity: Identity = Depends(get_identity)):
    return await submit_feedback(
        identity.user_id,
        fb.service,
        fb.rating,
        fb.comment,
        district=fb.district,
        office=fb.office,
        officer=fb.officer,
        issue_type=fb.issue_type,
        session_id=fb.session_id,
        interest_id=fb.interest_id,
    )


@router.get("/admin/analytics/bottlenecks")
async def get_bottlenecks(identity: Identity = Depends(get_identity)):
    if not can_view_analytics(identity.role):
        raise HTTPException(403, "Officer/admin role required.")
    return await bottlenecks()


@router.get("/admin/analytics/feedback")
async def get_feedback(identity: Identity = Depends(get_identity)):
    if not can_view_analytics(identity.role):
        raise HTTPException(403, "Officer/admin role required.")
    return await feedback_insights()


@router.get("/admin/analytics/service-quality")
async def get_service_quality(identity: Identity = Depends(get_identity)):
    if not can_view_analytics(identity.role):
        raise HTTPException(403, "Officer/admin role required.")
    return await service_quality()
