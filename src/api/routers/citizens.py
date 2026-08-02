"""Guest session bootstrap + session listing (plan §12, §14)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from src.api.deps import Identity, get_identity
from src.api.schemas import GuestSessionResponse, SessionInfo
from src.api.sessions import list_sessions, prune_empty_sessions

router = APIRouter(prefix="/citizens", tags=["citizens"])


class KycSignInRequest(BaseModel):
    display_name: str
    nic: str | None = None
    district: str | None = None


@router.post("/guest", response_model=GuestSessionResponse)
async def create_guest() -> GuestSessionResponse:
    """Bootstrap a guest user only — no empty session row until the first message.

    Returns a signed session token bound to the new user_id; the client sends it
    back as ``Authorization: Bearer`` so the server can trust the identity.
    """
    from src.api.sessions import new_guest_id
    from src.infrastructure.security.session_auth import mint_token

    uid = new_guest_id()
    return GuestSessionResponse(
        user_id=uid, session_id=None, role="guest", token=mint_token(uid, "guest")
    )


@router.post("/kyc/signin")
async def kyc_signin(req: KycSignInRequest, identity: Identity = Depends(get_identity)):
    """Sign in via KYC (demo) and upgrade the current device user to a verified
    citizen, keeping the SAME user_id so all prior chats and interests carry over.

    NOTE: this is a functional demo — it does not call a real digital-ID provider.
    It records a profile and mints a ``citizen``-role token. The NIC, if given, is
    masked before storage and never logged.
    """
    from src.api.sessions import new_guest_id
    from src.infrastructure.security.session_auth import mint_token
    from src.services.citizen_service.profile import claim_profile

    # Reuse the existing device id so history is retained; create one if none.
    uid = identity.user_id or new_guest_id()
    profile = await claim_profile(uid, req.display_name, req.district or "")
    return {
        "user_id": uid,
        "role": "citizen",
        "token": mint_token(uid, "citizen"),
        "display_name": profile.get("display_name", ""),
        "verified": True,
        "demo": True,
    }


@router.get("/sessions", response_model=list[SessionInfo])
async def get_sessions(identity: Identity = Depends(get_identity)) -> list[SessionInfo]:
    if not identity.user_id:
        return []
    await prune_empty_sessions(identity.user_id)
    rows = await list_sessions(identity.user_id)
    return [
        SessionInfo(
            session_id=r["id"],
            user_id=r["user_id"],
            title=r.get("title", "New conversation"),
            kind=r.get("kind", "text"),
            created_at=r.get("created_at", 0.0),
        )
        for r in rows
    ]
