"""Institution analytics + feedback endpoints (plan §14). RBAC: officer/admin."""

from __future__ import annotations

import csv
import io

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from pydantic import BaseModel

from src.api.deps import Identity, get_identity
from src.infrastructure.security.admin_auth import require_analytics_access
from src.services.analytics_service.aggregator import (
    bottlenecks,
    feedback_insights,
    service_quality,
    submit_feedback,
)

router = APIRouter(tags=["analytics"])


class AnalyticsFilter:
    def __init__(self, start: float | None = Query(default=None), end: float | None = Query(default=None),
                 service: str | None = Query(default=None), district: str | None = Query(default=None),
                 source: str | None = Query(default=None)):
        self.start, self.end = start, end
        self.service, self.district, self.source = service, district, source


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
async def get_bottlenecks(filters: AnalyticsFilter = Depends(), _admin: dict = Depends(require_analytics_access)):
    return await bottlenecks(**vars(filters))


@router.get("/admin/analytics/feedback")
async def get_feedback(filters: AnalyticsFilter = Depends(), _admin: dict = Depends(require_analytics_access)):
    return await feedback_insights(**{k: v for k, v in vars(filters).items() if k != "source"})


@router.get("/admin/analytics/service-quality")
async def get_service_quality(filters: AnalyticsFilter = Depends(), _admin: dict = Depends(require_analytics_access)):
    return await service_quality(**{k: v for k, v in vars(filters).items() if k != "source"})


@router.get("/admin/analytics/timing")
async def get_timing_intelligence(
    service: str | None = None,
    district: str | None = None,
    _admin: dict = Depends(require_analytics_access),
):
    """Where the seeded visit-time estimate and citizen reports disagree."""
    from src.services.analytics_service.aggregator import timing_intelligence

    return await timing_intelligence(service=service, district=district)


@router.get("/admin/analytics/export")
async def export_analytics(filters: AnalyticsFilter = Depends(), _admin: dict = Depends(require_analytics_access)):
    """Download a filtered event fact extract for the pitch/demo review."""
    from src.infrastructure.db.store import get_store
    from src.services.analytics_service.aggregator import EVENTS, _in_window

    rows = [r for r in await get_store().list(EVENTS) if _in_window(
        r, start=filters.start, end=filters.end, service=filters.service,
        district=filters.district, source=filters.source,
    )]
    out = io.StringIO()
    writer = csv.DictWriter(
        out, fieldnames=["created_at", "event_type", "service", "district", "source", "user_id", "session_id"]
    )
    writer.writeheader()
    writer.writerows({k: row.get(k) for k in writer.fieldnames} for row in rows)
    return Response(
        content=out.getvalue(), media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=purawasi-analytics.csv"},
    )
