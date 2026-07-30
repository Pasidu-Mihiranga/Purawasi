"""Admin authentication (plan-improvements W8).

Env-seeded single admin (``ADMIN_USERNAME`` + ``ADMIN_PASSWORD_HASH`` = sha256 of
the password). Login mints a compact HMAC-signed token (self-contained, no extra
dependency) validated by ``require_admin``. Separate from the citizen RBAC header
flow so the admin surface is genuinely gated.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import os
import time

from fastapi import Header, HTTPException

from src.infrastructure.config import settings

_PBKDF2_ROUNDS = 200_000


def hash_password(password: str) -> str:
    """Salted PBKDF2-HMAC-SHA256 hash: ``pbkdf2_sha256$rounds$salt$hash``.

    Generate a value for ADMIN_PASSWORD_HASH with:
        python -c "from src.infrastructure.security.admin_auth import hash_password; print(hash_password('YOUR_PW'))"
    """
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PBKDF2_ROUNDS)
    return f"pbkdf2_sha256${_PBKDF2_ROUNDS}${salt.hex()}${dk.hex()}"


def _verify_password(password: str, stored: str) -> bool:
    """Verify against a PBKDF2 hash, or a legacy unsalted SHA-256 hex (back-compat)."""
    if stored.startswith("pbkdf2_sha256$"):
        try:
            _, rounds, salt_hex, expected = stored.split("$", 3)
            dk = hashlib.pbkdf2_hmac(
                "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(rounds)
            )
            return hmac.compare_digest(dk.hex(), expected)
        except Exception:
            return False
    # Legacy: unsalted SHA-256 hex (deprecated — rehash with hash_password()).
    legacy = hashlib.sha256(password.encode("utf-8")).hexdigest()
    return hmac.compare_digest(legacy, stored)


def verify_credentials(username: str, password: str) -> bool:
    if not settings.admin_password_hash:
        return False
    user_ok = hmac.compare_digest(username or "", settings.admin_username or "")
    pass_ok = _verify_password(password or "", settings.admin_password_hash)
    return user_ok and pass_ok


def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _b64d(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def create_token(sub: str, ttl_seconds: int = 8 * 3600) -> str:
    payload = {"sub": sub, "role": "admin", "exp": int(time.time()) + ttl_seconds}
    body = _b64e(json.dumps(payload, separators=(",", ":")).encode())
    sig = hmac.new(settings.jwt_secret.encode(), body.encode(), hashlib.sha256).digest()
    return f"{body}.{_b64e(sig)}"


def verify_token(token: str) -> dict | None:
    try:
        body, sig = token.split(".", 1)
        expected = hmac.new(settings.jwt_secret.encode(), body.encode(), hashlib.sha256).digest()
        if not hmac.compare_digest(_b64d(sig), expected):
            return None
        payload = json.loads(_b64d(body))
        if payload.get("exp", 0) < int(time.time()):
            return None
        if payload.get("role") != "admin":
            return None
        return payload
    except Exception:
        return None


async def require_admin(authorization: str | None = Header(default=None)) -> dict:
    """FastAPI dependency for staff operations.

    Keycloak officer/admin tokens are preferred when configured. The compact
    environment-seeded admin token remains a deliberate demo/migration fallback
    until the staff realm users are provisioned in every deployment.
    """
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Admin authentication required.")
    raw_token = authorization.split(" ", 1)[1].strip()
    if settings.has_keycloak():
        from src.infrastructure.security.oidc import verify_keycloak_token

        claims = await asyncio.to_thread(verify_keycloak_token, raw_token)
        if claims and str(claims.get("role", "")).lower() in {"officer", "admin"}:
            return claims
        if not settings.allow_legacy_auth:
            raise HTTPException(401, "Invalid or insufficient staff token.")
    payload = verify_token(raw_token)
    if not payload:
        raise HTTPException(401, "Invalid or expired admin token.")
    return payload


async def require_analytics_access(authorization: str | None = Header(default=None)) -> dict:
    """Allow aggregate analytics to Keycloak analysts and above.

    The legacy custom admin token remains valid during migration. This dependency
    deliberately does not grant citizen-data access or enrichment mutation rights.
    """
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Analytics authentication required.")
    raw_token = authorization.split(" ", 1)[1].strip()
    if settings.has_keycloak():
        from src.infrastructure.security.oidc import verify_keycloak_token

        claims = await asyncio.to_thread(verify_keycloak_token, raw_token)
        if claims and str(claims.get("role", "")).lower() in {"analyst", "officer", "admin"}:
            return claims
        if not settings.allow_legacy_auth:
            raise HTTPException(401, "Invalid or insufficient analytics token.")
    payload = verify_token(raw_token)
    if payload:
        return payload
    raise HTTPException(401, "Invalid or expired analytics token.")
