"""Service workflow endpoints: checklist, eligibility, offices (plan §14)."""

from __future__ import annotations

from fastapi import APIRouter, Query

from src.services.checklist_service.eligibility import check_eligibility, detect_missing_documents
from src.services.checklist_service.generator import generate_checklist
from src.services.citizen_service.office_routing import find_offices

router = APIRouter(prefix="/services", tags=["services"])


@router.get("/{service_id}/checklist")
async def checklist(service_id: str, district: str | None = Query(default=None)):
    return await generate_checklist(service_id, district)


@router.get("/{service_id}/eligibility")
async def eligibility(service_id: str):
    return check_eligibility(service_id)


@router.get("/{service_id}/offices")
async def offices(service_id: str, district: str | None = Query(default=None)):
    return await find_offices(service_id, district)


@router.post("/{service_id}/missing-documents")
async def missing_documents(service_id: str, possessed: list[str]):
    return {"missing": detect_missing_documents(service_id, possessed)}
