"""Lightweight symmetric encryption for the sensitive-mapping store (plan §9).

Uses Fernet when ``ENCRYPTION_KEY`` is set; otherwise a clearly-labelled no-op
passthrough for local dev so the flow stays exercisable.
"""

from __future__ import annotations

import base64
import hashlib
from functools import lru_cache

from src.infrastructure.config import settings
from src.infrastructure.log import get_logger

log = get_logger(__name__)


@lru_cache
def _fernet():
    if not settings.encryption_key:
        return None
    try:
        from cryptography.fernet import Fernet

        key = settings.encryption_key
        # Allow a plain passphrase by deriving a urlsafe 32-byte key.
        if len(key) != 44:
            key = base64.urlsafe_b64encode(hashlib.sha256(key.encode()).digest()).decode()
        return Fernet(key)
    except Exception as exc:  # pragma: no cover
        log.warning(f"Encryption unavailable, storing plaintext (dev only): {exc}")
        return None


def encrypt(plaintext: str) -> str:
    f = _fernet()
    if f is None:
        return f"plain:{plaintext}"
    return f.encrypt(plaintext.encode()).decode()


def decrypt(ciphertext: str) -> str:
    if ciphertext.startswith("plain:"):
        return ciphertext[len("plain:") :]
    f = _fernet()
    if f is None:
        return ciphertext
    return f.decrypt(ciphertext.encode()).decode()
