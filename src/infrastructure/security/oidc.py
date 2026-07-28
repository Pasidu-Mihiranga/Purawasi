"""Keycloak-compatible OpenID Connect bearer-token verification.

This module is intentionally provider-neutral: it validates standard OIDC JWT
claims and maps Keycloak realm/client roles into Purawasi roles. The current
custom guest token remains available during migration, but production can turn
that compatibility path off with ``ALLOW_LEGACY_AUTH=false``.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from src.infrastructure.config import settings
from src.infrastructure.log import get_logger

log = get_logger(__name__)


@lru_cache(maxsize=4)
def _jwks_client(url: str):
    from jwt import PyJWKClient

    return PyJWKClient(url, cache_jwk_set=True, lifespan=300, timeout=5)


def _role_from_claims(claims: dict[str, Any]) -> str:
    """Map least-privilege Keycloak roles to the local RBAC vocabulary."""
    roles: set[str] = set()
    realm = claims.get("realm_access") or {}
    roles.update(str(r).lower() for r in realm.get("roles", []) if r)
    resource = claims.get("resource_access") or {}
    client = resource.get(settings.keycloak_client_id) or {}
    roles.update(str(r).lower() for r in client.get("roles", []) if r)
    # Support explicit namespaced claims from a realm mapper too.
    roles.update(str(r).lower() for r in claims.get("purawasi_roles", []) if r)
    for role in ("admin", "officer", "analyst", "citizen"):
        if role in roles:
            return role
    return "citizen"


def claims_to_identity(claims: dict[str, Any]) -> dict[str, Any] | None:
    subject = claims.get("sub")
    if not subject or not isinstance(subject, str):
        return None
    return {**claims, "sub": subject, "role": _role_from_claims(claims), "provider": "keycloak"}


def verify_keycloak_token(token: str) -> dict[str, Any] | None:
    """Validate a Keycloak access token, returning claims or ``None``.

    Discovery/JWKS failures are fail-closed for the OIDC path and are logged
    without exposing token contents. The caller decides whether a legacy local
    token may be attempted during migration.
    """
    if not settings.has_keycloak() or not settings.keycloak_jwks_url:
        return None
    try:
        import jwt

        key = _jwks_client(settings.keycloak_jwks_url).get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token,
            key.key,
            algorithms=["RS256"],
            audience=settings.keycloak_audience,
            issuer=settings.keycloak_issuer,
            options={"require": ["exp", "iat", "sub", "iss"]},
        )
        return claims_to_identity(claims)
    except Exception as exc:  # pragma: no cover - provider/network specific
        log.debug(f"Keycloak token rejected: {type(exc).__name__}")
        return None
