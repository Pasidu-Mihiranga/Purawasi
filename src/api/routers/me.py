"""Personalized "for you" surface (plan §12 extension).

Profile, next-service suggestions, and a profile-ranked news feed for the current
user (guest device id or KYC-claimed citizen). Identity comes from the signed
session token via ``get_identity`` — never a spoofable header.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from src.api.deps import Identity, get_identity
from src.services.citizen_service.profile import (
    build_suggestions,
    get_profile,
    news_feed,
)

router = APIRouter(prefix="/me", tags=["me"])

# These surfaces are non-sensitive and per-device: if the caller has no identity
# yet (first page paint, before the guest token exists) we serve sensible defaults
# with 200 rather than 401, so the "For you" panel never flashes an error.
# _ANON is a read-only stand-in — an identity-less caller must never be handed a
# stored profile, and must never create one, or every anonymous visitor would
# share a single row.
_ANON = "anonymous"

_EMPTY_PROFILE = {
    "user_id": _ANON,
    "display_name": "",
    "verified": False,
    "district": "",
    "top_services": [],
    "interests": 0,
}


@router.get("/profile")
async def profile(identity: Identity = Depends(get_identity)):
    if not identity.user_id:
        return dict(_EMPTY_PROFILE)
    return await get_profile(identity.user_id)


@router.get("/suggestions")
async def suggestions(identity: Identity = Depends(get_identity)):
    return {"suggestions": await build_suggestions(identity.user_id or _ANON)}


@router.get("/feed")
async def feed(identity: Identity = Depends(get_identity)):
    return {"items": await news_feed(identity.user_id or _ANON)}
