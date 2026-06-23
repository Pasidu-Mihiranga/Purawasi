"""Admin authentication (plan-improvements W8).

Env-seeded single admin (``ADMIN_USERNAME`` + ``ADMIN_PASSWORD_HASH`` = sha256 of
the password). Login mints a compact HMAC-signed token (self-contained, no extra
dependency) validated by ``require_admin``. Separate from the citizen RBAC header
flow so the admin surface is genuinely gated.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time

from fastapi import Header, HTTPException

from src.infrastructure.config import settings


def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def verify_credentials(username: str, password: str) -> bool:
    if not settings.admin_password_hash:
        return False
    user_ok = hmac.compare_digest(username or "", settings.admin_username or "")
    pass_ok = hmac.compare_digest(hash_password(password or ""), settings.admin_password_hash)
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
    """FastAPI dependency: 401 unless a valid admin bearer token is present."""
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Admin authentication required.")
    payload = verify_token(authorization.split(" ", 1)[1].strip())
    if not payload:
        raise HTTPException(401, "Invalid or expired admin token.")
    return payload
