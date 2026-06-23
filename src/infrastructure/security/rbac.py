"""Role-based access control (plan §9).

Roles: ``guest`` (anonymous session), ``citizen`` (claimed account),
``officer`` and ``admin`` (institution side). Citizens may only touch their own
data; officers/admins unlock analytics + enrichment approval.
"""

from __future__ import annotations

from enum import Enum


class Role(str, Enum):
    GUEST = "guest"
    CITIZEN = "citizen"
    OFFICER = "officer"
    ADMIN = "admin"


_RANK = {Role.GUEST: 0, Role.CITIZEN: 1, Role.OFFICER: 2, Role.ADMIN: 3}


def role_at_least(role: Role | str, minimum: Role) -> bool:
    role = Role(role) if not isinstance(role, Role) else role
    return _RANK[role] >= _RANK[minimum]


def can_access_user_data(actor_role: Role | str, actor_id: str, target_id: str) -> bool:
    role = Role(actor_role) if not isinstance(actor_role, Role) else actor_role
    if role_at_least(role, Role.OFFICER):
        return True
    return actor_id == target_id


def can_review_enrichment(role: Role | str) -> bool:
    return role_at_least(role, Role.OFFICER)


def can_view_analytics(role: Role | str) -> bool:
    return role_at_least(role, Role.OFFICER)
