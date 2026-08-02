"""Shared FastAPI dependencies: identity resolution + RBAC role extraction."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass

from fastapi import Header

from src.infrastructure.config import settings
from src.infrastructure.security.oidc import verify_keycloak_token
from src.infrastructure.security.rbac import Role
from src.infrastructure.security.session_auth import verify_token
from src.services.citizen_service.identity_link import link_guest_to_keycloak


@dataclass
class Identity:
    user_id: str | None
    role: Role
    authenticated: bool = False  # True only when backed by a verified token
    provider: str = "anonymous"
    # Raw ``X-User-Id`` as sent by the client. It is a *hint* used only to link a
    # device's prior guest history to a subject that just proved itself with a
    # Keycloak token. It never identifies the caller and never grants access.
    guest_hint: str | None = None


async def get_identity(
    authorization: str | None = Header(default=None),
    x_user_id: str | None = Header(default=None),
) -> Identity:
    """Resolve caller identity.

    Identity AND privilege come only from a verified token in the
    ``Authorization: Bearer`` header — either a Keycloak access token or the
    server-signed guest/citizen session token minted by ``/citizens/guest``.

    A bare ``X-User-Id`` header never identifies anyone. It used to be accepted
    as an unauthenticated continuity hint, which meant one signed-out visitor
    could read another's conversations simply by echoing their id back
    (``X-User-Id: guest-<uuid>``). Anonymous chats are private now: a signed-out
    visitor holds an unforgeable guest token, so only that browser can reach
    that history.
    """
    guest_hint = x_user_id if isinstance(x_user_id, str) and x_user_id.startswith("guest-") else None
    if authorization and authorization.lower().startswith("bearer "):
        raw_token = authorization.split(" ", 1)[1].strip()
        if settings.has_keycloak():
            payload = await asyncio.to_thread(verify_keycloak_token, raw_token)
            if payload:
                if guest_hint and payload.get("sub") != guest_hint:
                    try:
                        await link_guest_to_keycloak(guest_hint, str(payload.get("sub", "")))
                    except Exception:
                        # Authentication must not fail because an optional continuity
                        # migration is temporarily unavailable.
                        pass
                try:
                    role = Role(str(payload.get("role", "citizen")).lower())
                except ValueError:
                    role = Role.CITIZEN
                return Identity(
                    user_id=payload.get("sub"), role=role, authenticated=True,
                    provider="keycloak", guest_hint=guest_hint,
                )
            if not settings.allow_legacy_auth:
                return Identity(
                    user_id=None, role=Role.GUEST, authenticated=False, guest_hint=guest_hint
                )

        payload = verify_token(raw_token)
        if payload:
            try:
                role = Role(str(payload.get("role", "guest")).lower())
            except ValueError:
                role = Role.GUEST
            return Identity(
                user_id=payload.get("sub"), role=role, authenticated=True,
                provider="legacy", guest_hint=guest_hint,
            )

    return Identity(
        user_id=None, role=Role.GUEST, authenticated=False,
        provider="anonymous", guest_hint=guest_hint,
    )
