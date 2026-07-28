"""Voice endpoints (plan §14).

- ``POST /voice/token`` — mint a short-lived LiveKit JWT for the browser to join
  a room; the voice worker handles the call.
- ``POST /voice/ask`` — pragmatic browser fast-path (text in → streamed answer)
  that works without LiveKit for demos and low-bandwidth fallback.
"""

from __future__ import annotations

import json
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response, StreamingResponse

from src.api.deps import Identity, get_identity
from src.api.schemas import VoiceAskRequest, VoiceTokenRequest, VoiceTokenResponse
from src.api.sessions import bump_turns, ensure_session
from src.infrastructure.config import settings
from src.infrastructure.db.store import get_store, now_ts
from src.infrastructure.log import get_logger
from src.infrastructure.security.session_auth import mint_token
from src.voice.adapter import achat_stream_fast

router = APIRouter(prefix="/voice", tags=["voice"])
log = get_logger(__name__)

TURNS_TABLE = "st_turns"


@router.post("/token", response_model=VoiceTokenResponse)
async def voice_token(req: VoiceTokenRequest, identity: Identity = Depends(get_identity)):
    if not (settings.livekit_url and settings.livekit_api_key and settings.livekit_api_secret):
        raise HTTPException(503, "Voice transport not configured (LIVEKIT_* keys missing).")
    try:
        from livekit import api  # type: ignore
    except Exception as exc:  # pragma: no cover
        raise HTTPException(503, f"livekit not installed: {exc}") from exc

    room = req.room or f"voice-{uuid.uuid4().hex[:8]}"
    identity_name = identity.user_id or f"guest-{uuid.uuid4().hex[:6]}"
    token = (
        api.AccessToken(settings.livekit_api_key, settings.livekit_api_secret)
        .with_identity(identity_name)
        .with_name(identity_name)
        .with_grants(api.VideoGrants(room_join=True, room=room))
        .to_jwt()
    )
    return VoiceTokenResponse(
        token=token, url=settings.livekit_url, room=room, identity=identity_name
    )


@router.post("/stt")
async def voice_stt(
    audio: UploadFile = File(...),
    language: str = Form("auto"),
    ui_language: str = Form("en"),
    identity: Identity = Depends(get_identity),
):
    """Server-side speech-to-text via Whisper (the only reliable path for Sinhala
    and Tamil — browser Web Speech API does not support si-LK / ta-LK)."""
    data = await audio.read()
    if not data:
        raise HTTPException(400, "Empty audio upload.")
    lang = language if language in {"si", "ta", "en", "auto"} else "auto"
    hint = ui_language if ui_language in {"si", "ta", "en"} else "en"
    try:
        import asyncio

        from src.voice.stt import transcribe_detailed

        # STT does blocking network/inference I/O — keep it off the event loop.
        result = await asyncio.to_thread(
            transcribe_detailed, data, lang, audio.content_type or "audio/webm", hint
        )
    except Exception as exc:  # pragma: no cover
        log.warning(f"STT failed: {exc}")
        raise HTTPException(503, f"Speech recognition failed: {exc}") from exc
    if result.rejected_reason == "no_speech_detected":
        raise HTTPException(422, "No speech detected in audio.")
    return {
        **result.as_dict(),
        "language": lang,
        "ui_language": hint,
    }


@router.post("/tts")
async def voice_tts(
    text: str = Form(...),
    language: str = Form("en"),
    _: Identity = Depends(get_identity),
):
    """Server-side text-to-speech via Edge TTS for Sinhala/Tamil/English so voices
    exist even when the browser lacks a si-LK / ta-LK speech-synthesis voice."""
    lang = language if language in {"si", "ta", "en"} else "en"
    try:
        from src.voice.tts import synthesize_async

        # Async-native synthesis — calling the sync wrapper here would raise
        # because we're already inside the event loop (root cause of the old 503s).
        audio = await synthesize_async(text, lang)
    except Exception as exc:  # pragma: no cover
        log.warning(f"TTS failed: {exc}")
        audio = b""
    if not audio:
        raise HTTPException(503, "Speech synthesis unavailable.")
    return Response(content=audio, media_type="audio/mpeg")


@router.post("/ask")
async def voice_ask(req: VoiceAskRequest, identity: Identity = Depends(get_identity)):
    """Streamed fast-path answer for browser voice without LiveKit.

    Uses the voice fast path (``achat_stream_fast``) — a single streaming LLM call
    grounded by a time-boxed RAG + memory fetch — instead of the full multi-agent
    ``/chat`` graph, for a sub-2s latency budget. The turn is persisted into the
    caller's active session so voice history is retained like text chat.
    """
    text = req.text
    # Same rule as /chat: only a verified token names the speaker, so a body
    # user_id can't append to — or read back — someone else's voice history.
    caller = identity.user_id if identity.authenticated else None
    user_id, session_id = await ensure_session(
        caller, req.session_id if caller else None, kind="text"
    )
    minted_token = None if caller else mint_token(user_id, "guest")
    lang = req.language if req.language in {"si", "ta", "en"} else None

    store = get_store()
    await store.insert(
        TURNS_TABLE,
        {"session_id": session_id, "user_id": user_id, "role": "user",
         "content": text, "created_at": now_ts()},
    )

    async def gen():
        meta = {"type": "meta", "session_id": session_id, "user_id": user_id}
        if minted_token:
            meta["token"] = minted_token
        yield f"data: {json.dumps(meta)}\n\n"
        parts: list[str] = []
        async for tok in achat_stream_fast(text, user_id, lang):
            parts.append(tok)
            yield f"data: {json.dumps({'type': 'token', 'content': tok}, ensure_ascii=False)}\n\n"
        answer = "".join(parts).strip()
        try:
            await store.insert(
                TURNS_TABLE,
                {"session_id": session_id, "user_id": user_id, "role": "assistant",
                 "content": answer, "language": lang or "", "created_at": now_ts()},
            )
            count = await bump_turns(session_id)
            from src.services.chat_service.titler import maybe_autotitle

            await maybe_autotitle(session_id, count)
        except Exception:  # pragma: no cover
            pass
        yield f"data: {json.dumps({'type': 'done', 'session_id': session_id})}\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream")
