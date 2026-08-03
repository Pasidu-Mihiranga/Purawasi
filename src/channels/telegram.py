"""Telegram Bot API adapter for the shared citizen conversation pipeline."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

import httpx

from src.infrastructure.config import settings
from src.infrastructure.log import get_logger

log = get_logger(__name__)

TELEGRAM_TEXT_LIMIT = 4096
_LOCAL_CLAIMS: set[str] = set()


class TelegramConfigError(RuntimeError):
    """Raised when the Telegram adapter is used without runtime settings."""


class TelegramProviderError(RuntimeError):
    """Raised when Telegram rejects an outbound request."""


@dataclass(frozen=True)
class TelegramEvent:
    """Normalized Telegram update consumed by the API router."""

    event_id: str
    chat_id: str | None = None
    sender_id: str | None = None
    message_type: str = "unknown"
    text: str | None = None
    timestamp: float | None = None


def _required(name: str, value: str | None) -> str:
    clean = (value or "").strip()
    if not clean:
        raise TelegramConfigError(f"Telegram setting {name} is not configured")
    return clean


def normalize_update(payload: dict[str, Any]) -> TelegramEvent | None:
    """Normalize one Telegram webhook update without retaining raw PII."""
    if not isinstance(payload, dict) or payload.get("update_id") is None:
        return None
    message = payload.get("message") or payload.get("edited_message")
    if not isinstance(message, dict):
        return None
    chat = message.get("chat") or {}
    sender = message.get("from") or {}
    if not isinstance(chat, dict):
        chat = {}
    if not isinstance(sender, dict):
        sender = {}
    message_type = "text" if isinstance(message.get("text"), str) else "unknown"
    if message.get("voice"):
        message_type = "voice"
    elif message.get("document"):
        message_type = "document"
    return TelegramEvent(
        event_id=str(payload["update_id"]),
        chat_id=str(chat["id"]) if chat.get("id") is not None else None,
        sender_id=str(sender["id"]) if sender.get("id") is not None else None,
        message_type=message_type,
        text=message["text"].strip() if isinstance(message.get("text"), str) else None,
        timestamp=float(message["date"]) if message.get("date") is not None else None,
    )


def chunk_text(text: str, limit: int = TELEGRAM_TEXT_LIMIT) -> list[str]:
    """Split long Unicode answers into Telegram-safe chunks."""
    if limit < 1:
        raise ValueError("Chunk limit must be positive")
    clean = text.strip()
    return [clean[i : i + limit] for i in range(0, len(clean), limit)] or [""]


class TelegramClient:
    """Small async client for Telegram Bot API operations used by the prototype."""

    def __init__(self) -> None:
        token = _required("TELEGRAM_BOT_TOKEN", settings.telegram_bot_token)
        self.base_url = f"https://api.telegram.org/bot{token}"

    async def _call(self, method: str, payload: dict[str, Any]) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(f"{self.base_url}/{method}", json=payload)
        if response.is_error:
            log.warning("Telegram outbound request rejected (method=%s status=%s)", method, response.status_code)
            raise TelegramProviderError(f"Telegram {method} failed with HTTP {response.status_code}")
        try:
            data = response.json()
        except (ValueError, json.JSONDecodeError) as exc:
            raise TelegramProviderError("Telegram returned a non-JSON response") from exc
        if not isinstance(data, dict) or data.get("ok") is not True:
            raise TelegramProviderError(f"Telegram {method} returned an unsuccessful response")
        return data

    async def get_me(self) -> dict[str, Any]:
        return await self._call("getMe", {})

    async def set_webhook(self, url: str, secret_token: str | None = None) -> dict[str, Any]:
        payload: dict[str, Any] = {"url": _required("webhook_url", url)}
        if secret_token:
            payload["secret_token"] = secret_token
        return await self._call("setWebhook", payload)

    async def send_text(self, chat_id: str, text: str) -> dict[str, Any]:
        clean_chat_id = _required("chat_id", chat_id)
        if not text.strip():
            raise ValueError("Telegram text cannot be empty")
        return await self._call("sendMessage", {"chat_id": clean_chat_id, "text": text[:TELEGRAM_TEXT_LIMIT]})


async def claim_event(event_id: str) -> bool:
    """Deduplicate updates across instances with Redis, with a local fallback."""
    event_key = f"telegram:inbound:{event_id}"
    try:
        from redis.asyncio import Redis

        client = Redis.from_url(settings.redis_url, decode_responses=True)
        try:
            claimed = await client.set(event_key, "1", nx=True, ex=86400)
            return bool(claimed)
        finally:
            await client.aclose()
    except Exception as exc:  # pragma: no cover - depends on local Redis state
        log.warning("Telegram Redis dedup unavailable; using process-local fallback: %s", exc)
    if event_id in _LOCAL_CLAIMS:
        return False
    _LOCAL_CLAIMS.add(event_id)
    return True
