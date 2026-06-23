"""Shared FastAPI dependencies: identity resolution + RBAC role extraction."""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import Header

from src.api.sessions import is_guest
from src.infrastructure.security.rbac import Role


@dataclass
class Identity:
    user_id: str | None
    role: Role


async def get_identity(
    x_user_id: str | None = Header(default=None),
    x_user_role: str | None = Header(default=None),
) -> Identity:
    """Resolve caller identity from headers. Anonymous callers become guests."""
    role = Role.GUEST
    if x_user_role:
        try:
            role = Role(x_user_role.lower())
        except ValueError:
            role = Role.GUEST
    elif x_user_id and not is_guest(x_user_id):
        role = Role.CITIZEN
    return Identity(user_id=x_user_id, role=role)
