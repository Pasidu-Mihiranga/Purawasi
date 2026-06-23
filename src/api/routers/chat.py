"""SSE chat endpoint (plan §14). Streams stage events + answer tokens."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from src.agents.orchestrator import run_chat_stream
from src.agents.state import GraphState
from src.api.deps import Identity, get_identity
from src.api.schemas import ChatRequest
from src.api.sessions import bump_turns, ensure_session
from src.infrastructure.db.store import get_store, now_ts
from src.infrastructure.log import get_logger
from src.infrastructure.security.rbac import Role

router = APIRouter(tags=["chat"])
log = get_logger(__name__)

TURNS_TABLE = "st_turns"


def _sse(data: dict) -> str:
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post("/chat")
async def chat(req: ChatRequest, identity: Identity = Depends(get_identity)):
    # Bind the turn to the authenticated user when a token is present; fall back to
    # the body user_id only for unauthenticated guests (continuity).
    caller = identity.user_id if identity.authenticated else (req.user_id or identity.user_id)
    user_id, session_id = await ensure_session(caller, req.session_id, kind="text")
    store = get_store()
    await store.insert(
        TURNS_TABLE,
        {"session_id": session_id, "user_id": user_id, "role": "user",
         "content": req.message, "created_at": now_ts()},
    )

    state = GraphState(
        message=req.message,
        user_id=user_id,
        session_id=session_id,
        requested_language=req.language,
        low_bandwidth=req.low_bandwidth,
    )
    if req.district:
        state.meta["district"] = req.district

    async def event_gen():
        yield _sse({"type": "meta", "session_id": session_id, "user_id": user_id})
        try:
            async for event in run_chat_stream(state):
                yield _sse(event)
        except Exception as exc:  # pragma: no cover
            log.exception("chat stream failed")
            yield _sse({"type": "error", "message": str(exc)})
            return
        # persist assistant turn + bump session
        await store.insert(
            TURNS_TABLE,
            {"session_id": session_id, "user_id": user_id, "role": "assistant",
             "content": state.answer, "language": state.language,
             "meta": {
                 "timings": state.timings,
                 "route": {"kind": state.route_kind, "label": state.route_label},
                 "blocks": [
                     {"kind": k, "data": v}
                     for k, v in [
                         ("checklist", state.meta.get("checklist")),
                         ("journey", state.meta.get("checklist", {}).get("journey") if state.meta.get("checklist") else None),
                     ]
                     if v
                 ],
             },
             "created_at": now_ts()},
        )
        count = await bump_turns(session_id)
        try:
            from src.infrastructure.tasks import spawn
            from src.services.chat_service.titler import maybe_autotitle

            spawn(maybe_autotitle(session_id, count), name="autotitle")
        except Exception:
            pass

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/chat/reset")
async def reset(req: ChatRequest):
    user_id, session_id = await ensure_session(req.user_id, None, kind="text")
    return {"user_id": user_id, "session_id": session_id}


@router.get("/sessions/{session_id}/turns")
async def get_turns(session_id: str, identity: Identity = Depends(get_identity)):
    store = get_store()
    # Ownership check: a caller may only read a session they own (officers/admins
    # may read any). Prevents enumerating other citizens' conversations (IDOR).
    session = await store.get("chat_sessions", session_id)
    if session is None:
        raise HTTPException(404, "Session not found.")
    is_staff = identity.role in (Role.OFFICER, Role.ADMIN)
    if not is_staff and session.get("user_id") != identity.user_id:
        raise HTTPException(403, "You do not have access to this session.")
    rows = await store.list(TURNS_TABLE, where={"session_id": session_id},
                            order_by="created_at", desc=False)
    return [
        {
            "role": r["role"],
            "content": r["content"],
            "language": r.get("language", "en"),
            "timings": (r.get("meta") or {}).get("timings"),
            "route": (r.get("meta") or {}).get("route"),
            "blocks": (r.get("meta") or {}).get("blocks"),
        }
        for r in rows
    ]
