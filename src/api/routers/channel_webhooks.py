"""Inbound/outbound bridge for citizen messaging providers."""

from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import PlainTextResponse

from src.agents.orchestrator import run_chat_stream
from src.agents.state import GraphState
from src.api.sessions import bump_turns
from src.channels.telegram import (
    TelegramClient,
    TelegramConfigError,
    TelegramEvent,
    TelegramProviderError,
    normalize_update,
)
from src.channels.telegram import (
    chunk_text as telegram_chunk_text,
)
from src.channels.telegram import (
    claim_event as claim_telegram_event,
)
from src.channels.whatsapp import (
    WhatsAppClient,
    WhatsAppConfigError,
    WhatsAppEvent,
    WhatsAppProviderError,
    chunk_text,
    claim_event,
    normalize_events,
    verify_signature,
)
from src.infrastructure.config import settings
from src.infrastructure.db.store import get_store, now_ts
from src.infrastructure.log import get_logger
from src.infrastructure.tasks import spawn

router = APIRouter(prefix="/webhooks", tags=["channel webhooks"])
log = get_logger(__name__)

TURNS_TABLE = "st_turns"


def _configured_for_webhook() -> bool:
    return bool(settings.whatsapp_app_secret and settings.whatsapp_verify_token)


def _pseudonym(value: str) -> str:
    salt = settings.pii_salt.encode("utf-8")
    digest = hmac.new(salt, value.encode("utf-8"), hashlib.sha256).hexdigest()
    return digest[:32]


def _channel_user_id(sender_id: str) -> str:
    return f"whatsapp-{_pseudonym(sender_id)}"


def _recipient_hash(recipient_id: str | None) -> str | None:
    return _pseudonym(recipient_id) if recipient_id else None


def append_block_text(answer: str, state: GraphState) -> str:
    """Fold rich inline blocks into the text answer for messaging channels.

    Telegram and WhatsApp can only send text, so anything the web UI renders as
    a card is invisible to them unless it is flattened here. Without this the
    visit-timing guidance silently disappears for messenger users.
    """
    extra = state.meta.get("visit_plan_text")
    if not answer or not extra:
        return answer
    return f"{answer}\n\n{extra}".strip()


async def _safe_log(
    event_type: str,
    *,
    user_id: str | None = None,
    session_id: str | None = None,
    event_id: str | None = None,
    meta: dict[str, Any] | None = None,
    occurred_at: float | None = None,
    channel: str = "whatsapp",
) -> None:
    try:
        from src.services.analytics_service.aggregator import log_event

        await log_event(
            event_type,
            user_id=user_id,
            session_id=session_id,
            meta={"channel": channel, **(meta or {})},
            source=channel,
            idempotency_key=f"{channel}:{event_type}:{event_id}" if event_id else None,
            occurred_at=occurred_at,
        )
    except Exception as exc:  # pragma: no cover - telemetry must not stop replies
        log.warning("WhatsApp analytics event failed (type=%s): %s", event_type, exc)


async def _ensure_session(user_id: str, sender_id: str) -> str:
    """Return one durable session per pseudonymous WhatsApp sender."""
    store = get_store()
    session_id = f"whatsapp-{_pseudonym(sender_id)}"
    existing = await store.get("chat_sessions", session_id)
    if existing:
        if existing.get("user_id") != user_id:
            raise RuntimeError("WhatsApp session ownership conflict")
        return session_id
    await store.insert(
        "chat_sessions",
        {
            "id": session_id,
            "user_id": user_id,
            "title": "WhatsApp conversation",
            "kind": "text",
            "turn_count": 0,
            "created_at": now_ts(),
        },
    )
    return session_id


async def _process_status(event: WhatsAppEvent) -> None:
    await _safe_log(
        "channel_delivery_status",
        event_id=event.event_id,
        occurred_at=event.timestamp,
        meta={
            "status": event.status,
            "recipient_hash": _recipient_hash(event.recipient_id),
            "provider_message_id": event.event_id,
        },
    )


async def _process_message(event: WhatsAppEvent) -> None:
    if not event.sender_id:
        return
    user_id = _channel_user_id(event.sender_id)
    if event.message_type != "text" or not event.text:
        await _safe_log(
            "channel_message_unsupported",
            user_id=user_id,
            event_id=event.event_id,
            meta={"message_type": event.message_type},
            occurred_at=event.timestamp,
        )
        return

    session_id = await _ensure_session(user_id, event.sender_id)
    store = get_store()
    await store.insert(
        TURNS_TABLE,
        {
            "session_id": session_id,
            "user_id": user_id,
            "role": "user",
            "content": event.text,
            "created_at": now_ts(),
            "meta": {"channel": "whatsapp", "provider_message_id": event.event_id},
        },
    )
    await _safe_log(
        "channel_message_received",
        user_id=user_id,
        session_id=session_id,
        event_id=event.event_id,
        meta={"provider_message_id": event.event_id, "message_type": event.message_type},
        occurred_at=event.timestamp,
    )

    state = GraphState(
        message=event.text,
        user_id=user_id,
        session_id=session_id,
        requested_language="auto",
    )
    answer = ""
    try:
        async for item in run_chat_stream(state):
            if item.get("type") == "done":
                answer = str(item.get("answer") or state.answer or "").strip()
        answer = answer or state.answer.strip()
        # Text-only channels cannot render inline blocks; flatten them in.
        answer = append_block_text(answer, state)
    except Exception as exc:  # pragma: no cover - provider/model dependent
        await _safe_log(
            "channel_message_failed",
            user_id=user_id,
            session_id=session_id,
            event_id=event.event_id,
            meta={"stage": "orchestrator", "error_type": type(exc).__name__},
        )
        log.exception("WhatsApp message orchestration failed")
        return

    if not answer:
        await _safe_log(
            "channel_message_failed",
            user_id=user_id,
            session_id=session_id,
            event_id=event.event_id,
            meta={"stage": "empty_answer"},
        )
        return

    await store.insert(
        TURNS_TABLE,
        {
            "session_id": session_id,
            "user_id": user_id,
            "role": "assistant",
            "content": answer,
            "language": state.language,
            "meta": {"channel": "whatsapp", "timings": state.timings},
            "created_at": now_ts(),
        },
    )
    await bump_turns(session_id)

    try:
        client = WhatsAppClient()
        accepted_ids: list[str] = []
        for chunk in chunk_text(answer):
            response = await client.send_text(event.sender_id, chunk)
            for message in response.get("messages") or []:
                if isinstance(message, dict) and message.get("id"):
                    accepted_ids.append(str(message["id"]))
        await _safe_log(
            "channel_message_accepted",
            user_id=user_id,
            session_id=session_id,
            event_id=event.event_id,
            meta={
                "provider_message_ids": accepted_ids,
                "delivery_state": "accepted_by_provider",
            },
        )
    except (WhatsAppConfigError, WhatsAppProviderError, ValueError) as exc:
        await _safe_log(
            "channel_message_failed",
            user_id=user_id,
            session_id=session_id,
            event_id=event.event_id,
            meta={"stage": "provider_send", "error_type": type(exc).__name__},
        )
        log.warning("WhatsApp reply was not accepted by provider: %s", exc)


async def _process_event(event: WhatsAppEvent) -> None:
    if event.kind == "status":
        await _process_status(event)
    else:
        await _process_message(event)


def _telegram_user_id(sender_id: str) -> str:
    return f"telegram-{_pseudonym(sender_id)}"


async def _ensure_telegram_session(user_id: str, chat_id: str) -> str:
    session_id = f"telegram-{_pseudonym(chat_id)}"
    store = get_store()
    existing = await store.get("chat_sessions", session_id)
    if existing:
        if existing.get("user_id") != user_id:
            raise RuntimeError("Telegram session ownership conflict")
        return session_id
    await store.insert(
        "chat_sessions",
        {
            "id": session_id,
            "user_id": user_id,
            "title": "Telegram conversation",
            "kind": "text",
            "turn_count": 0,
            "created_at": now_ts(),
        },
    )
    return session_id


async def _process_telegram_message(event: TelegramEvent) -> None:
    if not event.chat_id or not event.sender_id:
        return
    user_id = _telegram_user_id(event.sender_id)
    if event.message_type != "text" or not event.text:
        await _safe_log(
            "channel_message_unsupported",
            user_id=user_id,
            event_id=event.event_id,
            meta={"message_type": event.message_type},
            occurred_at=event.timestamp,
            channel="telegram",
        )
        return

    session_id = await _ensure_telegram_session(user_id, event.chat_id)
    store = get_store()
    await store.insert(
        TURNS_TABLE,
        {
            "session_id": session_id,
            "user_id": user_id,
            "role": "user",
            "content": event.text,
            "created_at": now_ts(),
            "meta": {"channel": "telegram", "provider_message_id": event.event_id},
        },
    )
    await _safe_log(
        "channel_message_received",
        user_id=user_id,
        session_id=session_id,
        event_id=event.event_id,
        meta={"provider_message_id": event.event_id, "message_type": event.message_type},
        occurred_at=event.timestamp,
        channel="telegram",
    )

    state = GraphState(message=event.text, user_id=user_id, session_id=session_id, requested_language="auto")
    answer = ""
    try:
        async for item in run_chat_stream(state):
            if item.get("type") == "done":
                answer = str(item.get("answer") or state.answer or "").strip()
        answer = answer or state.answer.strip()
        # Text-only channels cannot render inline blocks; flatten them in.
        answer = append_block_text(answer, state)
    except Exception as exc:  # pragma: no cover - provider/model dependent
        await _safe_log(
            "channel_message_failed",
            user_id=user_id,
            session_id=session_id,
            event_id=event.event_id,
            meta={"stage": "orchestrator", "error_type": type(exc).__name__},
            channel="telegram",
        )
        log.exception("Telegram message orchestration failed")
        return

    if not answer:
        await _safe_log(
            "channel_message_failed",
            user_id=user_id,
            session_id=session_id,
            event_id=event.event_id,
            meta={"stage": "empty_answer"},
            channel="telegram",
        )
        return

    await store.insert(
        TURNS_TABLE,
        {
            "session_id": session_id,
            "user_id": user_id,
            "role": "assistant",
            "content": answer,
            "language": state.language,
            "meta": {"channel": "telegram", "timings": state.timings},
            "created_at": now_ts(),
        },
    )
    await bump_turns(session_id)

    try:
        client = TelegramClient()
        accepted_ids: list[str] = []
        for chunk in telegram_chunk_text(answer):
            response = await client.send_text(event.chat_id, chunk)
            result = response.get("result") or {}
            if isinstance(result, dict) and result.get("message_id") is not None:
                accepted_ids.append(str(result["message_id"]))
        await _safe_log(
            "channel_message_accepted",
            user_id=user_id,
            session_id=session_id,
            event_id=event.event_id,
            meta={"provider_message_ids": accepted_ids, "delivery_state": "accepted_by_provider"},
            channel="telegram",
        )
    except (TelegramConfigError, TelegramProviderError, ValueError) as exc:
        await _safe_log(
            "channel_message_failed",
            user_id=user_id,
            session_id=session_id,
            event_id=event.event_id,
            meta={"stage": "provider_send", "error_type": type(exc).__name__},
            channel="telegram",
        )
        log.warning("Telegram reply was not accepted by provider: %s", exc)


@router.post("/telegram")
async def telegram_events(request: Request):
    """Verify, deduplicate, and asynchronously process Telegram updates."""
    if not settings.telegram_bot_token or not settings.telegram_webhook_secret:
        raise HTTPException(503, "Telegram webhook is not configured.")
    supplied = request.headers.get("x-telegram-bot-api-secret-token", "")
    if not hmac.compare_digest(supplied, settings.telegram_webhook_secret):
        raise HTTPException(401, "Invalid Telegram webhook secret.")
    try:
        payload = await request.json()
    except (TypeError, ValueError) as exc:
        raise HTTPException(400, "Invalid Telegram webhook JSON.") from exc
    event = normalize_update(payload)
    if event is None:
        return {"ok": True, "received": 0, "accepted": 0}
    accepted = 0
    if await claim_telegram_event(event.event_id):
        spawn(_process_telegram_message(event), name="telegram-event")
        accepted = 1
    return {"ok": True, "received": 1, "accepted": accepted}


@router.get("/whatsapp")
async def whatsapp_verify(request: Request):
    """Handle Meta's webhook subscription challenge."""
    if not _configured_for_webhook():
        raise HTTPException(503, "WhatsApp webhook is not configured.")
    params = request.query_params
    mode = params.get("hub.mode")
    token = params.get("hub.verify_token") or ""
    challenge = params.get("hub.challenge")
    expected = settings.whatsapp_verify_token or ""
    if mode != "subscribe" or not hmac.compare_digest(token, expected) or not challenge:
        raise HTTPException(403, "WhatsApp webhook verification failed.")
    return PlainTextResponse(challenge)


@router.post("/whatsapp")
async def whatsapp_events(request: Request):
    """Verify, deduplicate, and enqueue WhatsApp Cloud API callbacks."""
    if not _configured_for_webhook():
        raise HTTPException(503, "WhatsApp webhook is not configured.")
    body = await request.body()
    if not verify_signature(body, request.headers.get("x-hub-signature-256")):
        raise HTTPException(401, "Invalid WhatsApp webhook signature.")
    try:
        payload = json.loads(body)
    except (TypeError, ValueError) as exc:
        raise HTTPException(400, "Invalid WhatsApp webhook JSON.") from exc
    if not isinstance(payload, dict):
        raise HTTPException(400, "Invalid WhatsApp webhook payload.")

    events = normalize_events(payload)
    accepted = 0
    for event in events:
        if (
            settings.whatsapp_phone_number_id
            and event.phone_number_id
            and event.phone_number_id != settings.whatsapp_phone_number_id
        ):
            continue
        if await claim_event(event.event_id):
            spawn(_process_event(event), name="whatsapp-event")
            accepted += 1
    return {"ok": True, "received": len(events), "accepted": accepted}
