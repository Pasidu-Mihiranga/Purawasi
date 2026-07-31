"""Recall + distillation (plan §5.2, §8.2).

- ``recall`` gathers semantically-relevant long-term facts + active procedures
  to ground the current turn.
- ``distill`` extracts durable facts/preferences from a conversation (LLM with a
  heuristic fallback) and writes them to long-term memory. Skipped on interrupted
  voice turns (plan §5 barge-in integrity).
"""

from __future__ import annotations

import json

from src.infrastructure.log import get_logger
from src.memory.schemas import Episode, Fact
from src.memory.stores import (
    add_episode,
    add_fact,
    get_episodes,
    get_procedures,
    recent_turns,
    search_facts,
)

log = get_logger(__name__)

DISTILL_AFTER_TURNS = 6
# Roll short-term turns into an episodic summary once a session grows past this.
CONSOLIDATE_EVERY = 10


async def recall(user_id: str, query: str) -> list[dict]:
    """Hybrid recall across the long-term tiers: semantic facts, episodic
    summaries of past sessions, and any in-progress service procedures."""
    if not user_id:
        return []
    facts = await search_facts(user_id, query)
    out = list(facts)
    for ep in await get_episodes(user_id, limit=2):
        summary = (ep.get("summary") or "").strip()
        if summary:
            out.append({"text": f"Earlier: {summary}", "kind": "episodic"})
    procs = await get_procedures(user_id)
    for p in procs:
        if p.get("status") == "in_progress":
            out.append({"text": f"In progress: {p['service']} — {p.get('step', '')}",
                        "kind": "procedure"})
    return out


async def consolidate(user_id: str, session_id: str) -> bool:
    """Logical ST→LT shift: when a session's short-term ring grows large, fold it
    into a single episodic summary so future sessions recall the gist cheaply."""
    if not user_id or not session_id:
        return False
    turns = await recent_turns(session_id)
    if len(turns) < CONSOLIDATE_EVERY:
        return False
    convo = "\n".join(f"{t['role']}: {t['content']}" for t in turns)
    summary = _llm_summary(convo) or _heuristic_summary(turns)
    if not summary:
        return False
    await add_episode(Episode(user_id=user_id, session_id=session_id, summary=summary))
    log.info(f"Consolidated session {session_id[:12]} into an episode")
    return True


def _heuristic_summary(turns: list[dict]) -> str:
    asks = [t["content"].strip() for t in turns if t.get("role") == "user"]
    if not asks:
        return ""
    return "Citizen asked about: " + "; ".join(a[:80] for a in asks[-4:])


def _llm_summary(convo: str) -> str | None:
    try:
        from langchain_core.messages import HumanMessage

        from src.infrastructure.llm.provider import get_router_llm

        llm = get_router_llm()
        prompt = (
            "Summarize this citizen ↔ assistant conversation in ONE sentence "
            "capturing which government service(s) were discussed and the outcome. "
            "Plain text only.\n\n" + convo
        )
        resp = llm.invoke([HumanMessage(content=prompt)])
        return (resp.content or "").strip()[:300] or None
    except Exception as exc:  # pragma: no cover
        log.debug(f"LLM summary unavailable: {exc}")
        return None


async def distill(user_id: str, turns: list[dict]) -> int:
    if not user_id or not turns:
        return 0
    convo = "\n".join(f"{t['role']}: {t['content']}" for t in turns[-8:])
    facts = _llm_extract(convo)
    if facts is None:
        facts = _heuristic_extract(turns)
    session_id = next((turn.get("session_id") for turn in turns if turn.get("session_id")), None)
    inserted = 0
    for text in facts:
        if await add_fact(Fact(
            user_id=user_id, text=text, source="conversation",
            session_id=session_id, confidence=0.7,
        )):
            inserted += 1
    if inserted:
        log.info(f"Distilled {inserted} new facts for user {user_id[:12]}")
    return inserted


def _heuristic_extract(turns: list[dict]) -> list[str]:
    """Cheap fallback: capture explicit self-statements from the citizen."""
    facts: list[str] = []
    cues = ("i live in", "my district is", "i am from", "i need", "i want",
            "i am applying", "my name is")
    for t in turns:
        if t.get("role") != "user":
            continue
        low = t["content"].lower()
        for cue in cues:
            if cue in low:
                facts.append(t["content"].strip()[:160])
                break
    return facts[:3]


def _llm_extract(convo: str) -> list[str] | None:
    try:
        from langchain_core.messages import HumanMessage

        from src.infrastructure.llm.provider import get_router_llm

        llm = get_router_llm()
        prompt = (
            "Extract durable facts/preferences about the citizen from this "
            "conversation that would help in future government-service interactions "
            "(e.g. district, service being pursued, family situation). Ignore "
            "transient questions. Return STRICT JSON: {\"facts\": [\"...\"]}. "
            "Empty list if none.\n\n" + convo
        )
        resp = llm.invoke([HumanMessage(content=prompt)])
        raw = (resp.content or "").strip()
        data = json.loads(raw[raw.find("{"): raw.rfind("}") + 1])
        return [f for f in data.get("facts", []) if f][:5]
    except Exception as exc:  # pragma: no cover
        log.debug(f"LLM distill unavailable: {exc}")
        return None
