"""Auto session titling — name chats after the first real message."""

from __future__ import annotations

from src.api.sessions import set_title
from src.infrastructure.db.store import get_store
from src.infrastructure.log import get_logger

log = get_logger(__name__)


async def maybe_autotitle(session_id: str, turn_count: int) -> None:
    store = get_store()
    session = await store.get("chat_sessions", session_id)
    if not session or turn_count < 1:
        return
    title = session.get("title") or "New conversation"
    if turn_count not in (1, 4):
        return
    if turn_count == 4 and title != "New conversation" and len(title) > 12:
        return

    turns = await store.list(
        "st_turns", where={"session_id": session_id}, order_by="created_at", desc=False
    )
    convo = "\n".join(f"{t['role']}: {t['content']}" for t in turns[:8])
    new_title = (_llm_title(convo) if turn_count >= 4 else None) or _fallback_title(turns)
    if new_title:
        await set_title(session_id, new_title[:60])


def _fallback_title(turns: list[dict]) -> str:
    for t in turns:
        if t.get("role") == "user":
            words = t["content"].split()
            return " ".join(words[:8])[:60]
    return "Conversation"


def _llm_title(convo: str) -> str | None:
    try:
        from langchain_core.messages import HumanMessage

        from src.infrastructure.llm.provider import get_router_llm

        llm = get_router_llm()
        prompt = (
            "Summarize this Sri Lankan government-services conversation into a 3–8 word "
            "title in the same language the citizen used (e.g. 'Passport renewal — Galle'). "
            "Return ONLY the title.\n\n" + convo
        )
        resp = llm.invoke([HumanMessage(content=prompt)])
        return (resp.content or "").strip().strip('"')
    except Exception as exc:  # pragma: no cover
        log.debug(f"Autotitle LLM unavailable: {exc}")
        return None
