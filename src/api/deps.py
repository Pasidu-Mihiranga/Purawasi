"""Shared FastAPI dependencies: identity resolution + RBAC role extraction."""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import Header

from src.infrastructure.security.rbac import Role
from src.infrastructure.security.session_auth import verify_token


@dataclass
class Identity:
    user_id: str | None
    role: Role
    authenticated: bool = False  # True only when backed by a verified token


async def get_identity(
    authorization: str | None = Header(default=None),
    x_user_id: str | None = Header(default=None),
) -> Identity:
    """Resolve caller identity.

    Privilege (role) and authenticated user_id come ONLY from a server-signed
    session token in the ``Authorization: Bearer`` header — never from a raw
    header, so roles can't be spoofed (no more ``X-User-Role`` trust). A bare
    ``X-User-Id`` is accepted as an *unauthenticated* guest identifier for
    continuity only; it never grants a role above guest.
    """
    if authorization and authorization.lower().startswith("bearer "):
        payload = verify_token(authorization.split(" ", 1)[1].strip())
        if payload:
            try:
                role = Role(str(payload.get("role", "guest")).lower())
            except ValueError:
                role = Role.GUEST
            return Identity(user_id=payload.get("sub"), role=role, authenticated=True)

    return Identity(user_id=x_user_id, role=Role.GUEST, authenticated=False)
