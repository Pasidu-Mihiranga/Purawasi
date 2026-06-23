"""Signed user session tokens.

Citizen/guest identity must come from a server-signed token, never from a raw
client header — otherwise anyone can claim any user_id or role (privilege
escalation, IDOR). A token is a compact HMAC-signed payload ``{sub, role, exp}``
verified with ``settings.jwt_secret`` (same primitive as the admin token, but a
separate ``typ`` so the two can't be confused).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time

from src.infrastructure.config import settings

_DEFAULT_TTL = 30 * 24 * 3600  # 30 days — long-lived guest/citizen session


def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _b64d(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def mint_token(user_id: str, role: str = "guest", ttl_seconds: int = _DEFAULT_TTL) -> str:
    payload = {
        "typ": "user",
        "sub": user_id,
        "role": role,
        "exp": int(time.time()) + ttl_seconds,
    }
    body = _b64e(json.dumps(payload, separators=(",", ":")).encode())
    sig = hmac.new(settings.jwt_secret.encode(), body.encode(), hashlib.sha256).digest()
    return f"{body}.{_b64e(sig)}"


def verify_token(token: str) -> dict | None:
    """Return the payload of a valid, unexpired user token, else None."""
    try:
        body, sig = token.split(".", 1)
        expected = hmac.new(settings.jwt_secret.encode(), body.encode(), hashlib.sha256).digest()
        if not hmac.compare_digest(_b64d(sig), expected):
            return None
        payload = json.loads(_b64d(body))
        if payload.get("typ") != "user":
            return None
        if payload.get("exp", 0) < int(time.time()):
            return None
        return payload
    except Exception:
        return None
