"""WhatsApp Cloud API adapter and inbound event normalization.

The adapter deliberately contains no citizen/business logic. Webhook events are
normalized here and handed to the existing orchestrator by the API router. This
keeps WhatsApp, Telegram, web, and mobile on the same memory, task, and analytics
path instead of creating a second intelligence stack.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import dataclass
from typing import Any

import httpx

from src.infrastructure.config import settings
from src.infrastructure.log import get_logger

log = get_logger(__name__)

WHATSAPP_TEXT_LIMIT = 4096
_LOCAL_CLAIMS: set[str] = set()


class WhatsAppConfigError(RuntimeError):
    """Raised when the Cloud API adapter is used without required settings."""


class WhatsAppProviderError(RuntimeError):
    """Raised when Meta rejects an outbound request."""


@dataclass(frozen=True)
class WhatsAppEvent:
    """Small, provider-neutral representation of one WhatsApp callback."""

    kind: str  # message | status
    event_id: str
    sender_id: str | None = None
    message_type: str | None = None
    text: str | None = None
    timestamp: float | None = None
    phone_number_id: str | None = None
    status: str | None = None
    recipient_id: str | None = None


def _required(name: str, value: str | None) -> str:
    value = (value or "").strip()
    if not value:
        raise WhatsAppConfigError(f"WhatsApp setting {name} is not configured")
    return value


def verify_signature(body: bytes, signature: str | None) -> bool:
    """Validate Meta's ``X-Hub-Signature-256`` header without leaking secrets."""
    secret = (settings.whatsapp_app_secret or "").encode("utf-8")
    supplied = (signature or "").strip()
    if not secret or not supplied.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(secret, body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, supplied)


def _timestamp(value: Any) -> float | None:
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def normalize_events(payload: dict[str, Any]) -> list[WhatsAppEvent]:
    """Normalize message and delivery-status entries from a Meta callback."""
    if payload.get("object") != "whatsapp_business_account":
        return []

    events: list[WhatsAppEvent] = []
    for entry in payload.get("entry") or []:
        if not isinstance(entry, dict):
            continue
        for change in entry.get("changes") or []:
            if not isinstance(change, dict):
                continue
            value = change.get("value") or {}
            if not isinstance(value, dict):
                continue
            metadata = value.get("metadata") or {}
            phone_number_id = metadata.get("phone_number_id")

            for message in value.get("messages") or []:
                if not isinstance(message, dict) or not message.get("id"):
                    continue
                text_data = message.get("text") or {}
                text = text_data.get("body") if isinstance(text_data, dict) else None
                events.append(
                    WhatsAppEvent(
                        kind="message",
                        event_id=str(message["id"]),
                        sender_id=str(message["from"]) if message.get("from") else None,
                        message_type=str(message.get("type")) if message.get("type") else None,
                        text=text.strip() if isinstance(text, str) else None,
                        timestamp=_timestamp(message.get("timestamp")),
                        phone_number_id=str(phone_number_id) if phone_number_id else None,
                    )
                )

            for status in value.get("statuses") or []:
                if not isinstance(status, dict) or not status.get("id"):
                    continue
                events.append(
                    WhatsAppEvent(
                        kind="status",
                        event_id=str(status["id"]),
                        recipient_id=(
                            str(status["recipient_id"])
                            if status.get("recipient_id")
                            else None
                        ),
                        timestamp=_timestamp(status.get("timestamp")),
                        phone_number_id=str(phone_number_id) if phone_number_id else None,
                        status=str(status["status"]) if status.get("status") else None,
                    )
                )
    return events


def chunk_text(text: str, limit: int = WHATSAPP_TEXT_LIMIT) -> list[str]:
    """Split an answer into WhatsApp-safe chunks without losing Unicode text."""
    if limit < 1:
        raise ValueError("Chunk limit must be positive")
    clean = text.strip()
    return [clean[i : i + limit] for i in range(0, len(clean), limit)] or [""]


def build_text_payload(recipient_id: str, text: str) -> dict[str, Any]:
    """Build the Cloud API request body for one outbound text message."""
    return {
        "messaging_product": "whatsapp",
        "to": recipient_id,
        "type": "text",
        "text": {"preview_url": False, "body": text[:WHATSAPP_TEXT_LIMIT]},
    }


class WhatsAppClient:
    """Minimal async Cloud API client for outbound prototype messages."""

    def __init__(self) -> None:
        self.access_token = _required("WHATSAPP_ACCESS_TOKEN", settings.whatsapp_access_token)
        self.phone_number_id = _required(
            "WHATSAPP_PHONE_NUMBER_ID", settings.whatsapp_phone_number_id
        )
        version = _required("WHATSAPP_API_VERSION", settings.whatsapp_api_version)
        self.api_version = version if version.startswith("v") else f"v{version}"

    async def send_text(self, recipient_id: str, text: str) -> dict[str, Any]:
        recipient = _required("recipient_id", recipient_id)
        if not text.strip():
            raise ValueError("WhatsApp text cannot be empty")
        url = (
            f"https://graph.facebook.com/{self.api_version}/"
            f"{self.phone_number_id}/messages"
        )
        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
        }
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                url, headers=headers, json=build_text_payload(recipient, text)
            )
        if response.is_error:
            log.warning("WhatsApp outbound request rejected (status=%s)", response.status_code)
            raise WhatsAppProviderError(
                f"WhatsApp outbound request failed with HTTP {response.status_code}"
            )
        try:
            data = response.json()
        except (ValueError, json.JSONDecodeError) as exc:
            raise WhatsAppProviderError("WhatsApp returned a non-JSON response") from exc
        if not isinstance(data, dict):
            raise WhatsAppProviderError("WhatsApp returned an invalid response")
        return data


async def claim_event(event_id: str) -> bool:
    """Claim a callback once, using Redis across instances and a local fallback.

    Compose/production should provide Redis. The process-local fallback keeps the
    single-process pitch prototype usable when Redis is not running, but it is
    intentionally not presented as multi-instance durability.
    """
    event_key = f"whatsapp:inbound:{event_id}"
    try:
        from redis.asyncio import Redis

        client = Redis.from_url(settings.redis_url, decode_responses=True)
        try:
            claimed = await client.set(event_key, "1", nx=True, ex=86400)
            return bool(claimed)
        finally:
            await client.aclose()
    except Exception as exc:  # pragma: no cover - depends on local Redis state
        log.warning("WhatsApp Redis dedup unavailable; using process-local fallback: %s", exc)

    # A lock is unnecessary for the common single-request path, but the set check
    # must be atomic for duplicate callbacks arriving in the same event loop turn.
    if event_id in _LOCAL_CLAIMS:
        return False
    _LOCAL_CLAIMS.add(event_id)
    return True

