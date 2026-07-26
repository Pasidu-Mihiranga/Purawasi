"""SSE chat endpoint (plan §14). Streams stage events + answer tokens."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from src.agents.orchestrator import run_chat_stream
from src.agents.state import GraphState
from src.api.deps import Identity, get_identity
from src.api.schemas import ChatRequest
from src.api.sessions import bump_turns, ensure_session
from src.infrastructure.db.store import get_store, now_ts
from src.infrastructure.log import get_logger
from src.infrastructure.security.rbac import Role
from src.infrastructure.security.session_auth import mint_token

router = APIRouter(tags=["chat"])
log = get_logger(__name__)

TURNS_TABLE = "st_turns"


def _sse(data: dict) -> str:
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post("/chat")
async def chat(req: ChatRequest, identity: Identity = Depends(get_identity)):
    # Identity comes only from a verified token. A caller without one is a brand
    # new anonymous visitor: give them a fresh guest id plus a signed token so the
    # browser keeps its own history, and nobody else can name their way into it by
    # putting a user_id in the request body.
    caller = identity.user_id if identity.authenticated else None
    user_id, session_id = await ensure_session(
        caller, req.session_id if caller else None, kind="text"
    )
    minted_token = None if caller else mint_token(user_id, "guest")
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

    async def _persist_assistant():
        """Save the assistant turn, bump the session, and autotitle. Runs as a
        detached task so it completes even if the browser closes the SSE stream
        (otherwise the answer was never saved and the chat looked empty on reload)."""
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

            # Autotitle is non-critical; let it run detached.
            spawn(maybe_autotitle(session_id, count), name="autotitle")
        except Exception:
            pass

    async def event_gen():
        meta = {"type": "meta", "session_id": session_id, "user_id": user_id}
        # Hand the fresh guest their token so the next request proves the same
        # identity — this is what keeps an anonymous visitor's history their own.
        if minted_token:
            meta["token"] = minted_token
        yield _sse(meta)
        persisted = False
        try:
            async for event in run_chat_stream(state):
                # Persist the answer SYNCHRONOUSLY just before forwarding "done".
                # The client is still waiting for done at this point, so it cannot
                # disconnect first — this is what makes the save reliable (a detached
                # task raced with connection teardown and was sometimes dropped).
                if event.get("type") == "done" and not persisted:
                    persisted = True
                    await _persist_assistant()
                yield _sse(event)
        except Exception as exc:  # pragma: no cover
            log.exception("chat stream failed")
            yield _sse({"type": "error", "message": str(exc)})
            if not persisted and state.answer:
                await _persist_assistant()
            return
        if not persisted:
            await _persist_assistant()

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


class FollowUpAnswer(BaseModel):
    session_id: str
    follow_up_id: str = Field(max_length=64)
    # Omit `value` (or send null) to decline; the question is then never re-asked.
    value: str | None = Field(default=None, max_length=60)


@router.post("/chat/followup")
async def answer_followup(
    body: FollowUpAnswer, identity: Identity = Depends(get_identity)
):
    """Record the citizen's answer to a follow-up question, or their decline."""
    from src.agents.followup import get as get_followup
    from src.agents.slots import mark_skipped, set_slot

    if not identity.user_id:
        raise HTTPException(401, "Identify first.")
    session = await get_store().get("chat_sessions", body.session_id)
    if session is None:
        raise HTTPException(404, "Session not found.")
    # Ownership: a follow-up answer writes durable personal state.
    is_staff = identity.role in (Role.OFFICER, Role.ADMIN)
    if not is_staff and session.get("user_id") != identity.user_id:
        raise HTTPException(403, "You do not have access to this session.")

    spec = get_followup(body.follow_up_id)
    if spec is None:
        raise HTTPException(404, "Unknown follow-up.")

    if body.value is None:
        await mark_skipped(body.session_id, body.follow_up_id)
        return {"recorded": False, "skipped": True}

    if not await set_slot(identity.user_id, body.session_id, spec.slot, body.value):
        raise HTTPException(400, f"Invalid value for {spec.slot}.")
    return {"recorded": True, "skipped": False, "slot": spec.slot, "value": body.value}


@router.post("/chat/reset")
async def reset(req: ChatRequest, identity: Identity = Depends(get_identity)):
    """Start a fresh conversation for the caller. An unverified body ``user_id``
    is ignored — otherwise anyone could open a conversation as someone else."""
    caller = identity.user_id if identity.authenticated else None
    user_id, session_id = await ensure_session(caller, None, kind="text")
    out = {"user_id": user_id, "session_id": session_id}
    if not caller:
        out["token"] = mint_token(user_id, "guest")
    return out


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
