"""LangGraph-style orchestrator (plan §5).

Topology:
    decision graph (guardrail ∥ router ∥ CAG ∥ language)  →  decide
        out_of_scope → refusal
        cache_hit    → stream cached answer
        proceed      → recall → supervisor fan-out → merge → save_memory

Exposed as an async generator of SSE-friendly events so the API can stream stage
updates and tokens. Heavy deps (LLMs) are optional — every node degrades to a
heuristic/extractive fallback so the flow always runs.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator

from src.agents import guardrail, language, router
from src.agents.nodes import knowledge_agent
from src.agents.state import GraphState
from src.infrastructure.config import settings
from src.infrastructure.log import get_logger
from src.services.chat_service import cag

log = get_logger(__name__)

REFUSALS = {
    "en": "I can only help with Sri Lankan government services — like passports, NIC, "
    "certificates, land, vehicles, business registration, and welfare. How can I help "
    "with one of those?",
    "si": "මට උදව් කළ හැක්කේ ශ්‍රී ලංකා රාජ්‍ය සේවා සම්බන්ධවයි — ගමන් බලපත්‍ර, හැඳුනුම්පත්, "
    "සහතික, ඉඩම්, වාහන වැනි. ඒවායින් එකකට උදව් කරන්නද?",
    "ta": "என்னால் இலங்கை அரசு சேவைகள் தொடர்பாக மட்டுமே உதவ முடியும் — கடவுச்சீட்டு, அடையாள "
    "அட்டை, சான்றிதழ்கள், நிலம், வாகனங்கள் போன்றவை. அவற்றில் ஒன்றுக்கு உதவட்டுமா?",
}


def _ev(event_type: str, **kw) -> dict:
    return {"type": event_type, **kw}


async def _supervise(state: GraphState) -> None:
    """Dispatch to specialized node(s). Compound routes fan out concurrently
    (plan-improvements W3) rather than running as a chain."""
    nodes = list(dict.fromkeys(r.node for r in state.routes)) or ["knowledge_agent"]

    async def _run(node: str) -> None:
        if node == "service_agent":
            from src.agents.nodes.service_agent import gather_service_context

            await gather_service_context(state)
        else:
            await asyncio.to_thread(knowledge_agent.gather_context, state)

    # Single route: direct await. Multiple: fan out in parallel, then merge.
    if len(nodes) == 1:
        await _run(nodes[0])
    else:
        await asyncio.gather(*(_run(n) for n in nodes))


def _classify_route(state: GraphState) -> tuple[str, str]:
    """Derive a (kind, label) route badge for the UI + telemetry."""
    if state.verdict == "out_of_scope":
        return "guardrail_out", "Guardrail · out of scope"
    if state.verdict == "smalltalk":
        return "direct", "Direct · no tool"
    if state.verdict == "cache_hit":
        return "cag", "CAG cache hit"
    node = state.routes[0].node if state.routes else "knowledge_agent"
    if node == "direct_agent":
        return "direct", "Direct · no tool"
    if node == "service_agent":
        svc = state.routes[0].service if state.routes else None
        return "service", f"Service · {svc}" if svc else "Service workflow"
    if node == "document_agent":
        return "document", "Document · OCR/forms"
    srcs = {s.get("source") for s in state.sources}
    # Prefer the authoritative source for the badge: official KB > community > web.
    if "official" in srcs:
        return "rag", "RAG · gov KB"
    if "community" in srcs:
        return "community", "Community · Reddit"
    if "web" in srcs:
        return "web", "Web · Tavily"
    if not state.sources:
        return "direct", "Direct · no tool"
    return "rag", "RAG · gov KB"


async def _run_decision_graph(state: GraphState) -> None:
    """Parallel pre-flight: language ∥ guardrail ∥ router ∥ CAG."""

    async def _bounded(label: str, fn, fallback=None):
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(fn), timeout=settings.model_call_timeout_seconds
            )
        except TimeoutError:
            log.warning(f"{label} timed out; using deterministic fallback")
            return fallback
        except Exception as exc:
            log.debug(f"{label} unavailable; using deterministic fallback: {exc}")
            return fallback

    def _language():
        detected = language.detect_language(state.message)
        # Detected non-English (incl. Singlish/Tanglish) wins so romanized input
        # is honoured even when the UI language is set to English.
        if detected in {"si", "ta", "singlish", "tanglish"}:
            lang = detected
        elif state.requested_language in {"si", "ta", "en"}:
            lang = state.requested_language
        else:
            lang = detected
        state.language = lang
        state.retrieval_query = state.message
        state.retrieval_query = language.translate_query_to_english(state.message, lang)

    def _guardrail():
        state.meta["injection"] = guardrail.is_injection_fast(state.message)
        state.meta["scope"] = guardrail.classify(state.message)
        state.in_scope = state.meta["scope"] != guardrail.OUT_OF_SCOPE

    def _router():
        state.routes = router.resolve_routes(state.message)

    def _cag():
        hit = cag.lookup(state.message)
        state.cag_answer = hit.answer if hit else None

    await asyncio.gather(
        _bounded("language detection/translation", _language),
        _bounded("guardrail", _guardrail),
        _bounded("router", _router),
        _bounded("CAG lookup", _cag),
    )

    if not state.language:
        state.language = language.detect_language(state.message)
        state.retrieval_query = state.message
    if not state.meta.get("scope"):
        state.meta["scope"] = guardrail.classify_heuristic(state.message)
        state.in_scope = state.meta["scope"] != guardrail.OUT_OF_SCOPE
    if not state.routes:
        state.routes = router.resolve_routes_heuristic(state.message)

    scope = state.meta.get("scope", guardrail.IN_SCOPE)
    if state.meta.get("injection"):
        state.verdict = "out_of_scope"  # injection → safe refusal path
    elif scope == guardrail.OUT_OF_SCOPE:
        state.verdict = "out_of_scope"
    elif scope == guardrail.SMALLTALK:
        state.verdict = "smalltalk"
    elif state.cag_answer:
        state.verdict = "cache_hit"
    else:
        state.verdict = "proceed"


async def run_chat_stream(state: GraphState) -> AsyncIterator[dict]:
    t0 = time.perf_counter()

    def _ms(since: float) -> float:
        return round((time.perf_counter() - since) * 1000, 1)

    grounded: bool | None = None

    # ---- decision graph (parallel pre-flight) ----
    yield _ev("stage", stage="Understanding", status="running")
    td = time.perf_counter()
    await _run_decision_graph(state)
    state.timings["decision"] = _ms(td)
    yield _ev(
        "stage", stage="Understanding", status="done",
        detail=f"language={state.language}, verdict={state.verdict}",
    )

    # ---- smalltalk / greetings → warm direct answer ----
    if state.verdict == "smalltalk":
        from src.agents.nodes import direct_agent

        state.route_kind, state.route_label = _classify_route(state)
        yield _ev("route", kind=state.route_kind, label=state.route_label)
        yield _ev("stage", stage="Response", status="running")
        parts: list[str] = []
        async for tok in direct_agent.answer_smalltalk(state):
            parts.append(tok)
            yield _ev("token", content=tok)
        state.answer = "".join(parts).strip()
        yield _ev("stage", stage="Response", status="done")
        state.timings["total"] = _ms(t0)
        await _record(state, grounded)
        yield _ev("done", answer=state.answer, verdict=state.verdict, timings=state.timings,
                  route=state.route_label)
        return

    # ---- out of scope (graceful redirect; safe refusal on injection) ----
    if state.verdict == "out_of_scope":
        from src.agents.nodes import direct_agent

        state.route_kind, state.route_label = _classify_route(state)
        yield _ev("route", kind=state.route_kind, label=state.route_label)
        if state.meta.get("injection"):
            answer = REFUSALS.get(state.language, REFUSALS["en"])
            state.answer = answer
            for word in answer.split(" "):
                yield _ev("token", content=word + " ")
        else:
            yield _ev("stage", stage="Response", status="running")
            parts2: list[str] = []
            async for tok in direct_agent.answer_redirect(state):
                parts2.append(tok)
                yield _ev("token", content=tok)
            state.answer = "".join(parts2).strip()
            yield _ev("stage", stage="Response", status="done")
        state.timings["total"] = _ms(t0)
        await _record(state, grounded)
        yield _ev("done", answer=state.answer, verdict=state.verdict, timings=state.timings,
                  route=state.route_label)
        return

    # ---- CAG cache hit ----
    if state.verdict == "cache_hit":
        state.route_kind, state.route_label = _classify_route(state)
        yield _ev("route", kind=state.route_kind, label=state.route_label)
        yield _ev("stage", stage="Cache", status="done", detail="instant FAQ answer")
        answer = state.cag_answer or ""
        state.answer = answer
        for word in answer.split(" "):
            yield _ev("token", content=word + " ")
        state.timings["total"] = _ms(t0)
        await _record(state, grounded)
        yield _ev("done", answer=answer, verdict=state.verdict, timings=state.timings,
                  route=state.route_label)
        return

    # ---- main graph: recall → retrieval → synthesis → verify → save_memory ----
    yield _ev("stage", stage="Service Resolution", status="done",
              detail=", ".join(r.service or "general" for r in state.routes))

    try:
        from src.services.analytics_service.aggregator import log_event

        svc = state.routes[0].service if state.routes else None
        await log_event(
            "service_query", service=svc, district=state.meta.get("district"),
            user_id=state.user_id, session_id=state.session_id,
        )
    except Exception:
        pass

    tr = time.perf_counter()

    async def _do_recall() -> None:
        try:
            from src.memory.memory_ops import recall

            state.recalled_memory = await recall(
                state.user_id, state.retrieval_query or state.message
            )
        except Exception as exc:  # pragma: no cover
            log.debug(f"Recall skipped: {exc}")
        # Slots answered earlier ("renewal", "lost") must reach synthesis, or the
        # follow-up question was pointless.
        try:
            from src.agents.slots import get_slots

            slots = await get_slots(state.user_id, state.session_id)
            if slots:
                state.meta["slots"] = slots
                if slots.get("district") and not state.meta.get("district"):
                    state.meta["district"] = slots["district"]
        except Exception as exc:  # pragma: no cover
            log.debug(f"slot recall skipped: {exc}")

    yield _ev("stage", stage="Recall", status="running")
    yield _ev("stage", stage="Retrieval", status="running")
    tret = time.perf_counter()

    async def _bounded_supervise() -> None:
        try:
            await asyncio.wait_for(
                _supervise(state), timeout=settings.model_call_timeout_seconds
            )
        except TimeoutError:
            log.warning("retrieval timed out; continuing with deterministic response")
        except Exception as exc:
            log.warning(f"retrieval failed; continuing with deterministic response: {exc}")

    await asyncio.gather(_do_recall(), _bounded_supervise())
    state.timings["recall"] = _ms(tr)
    state.timings["retrieval"] = _ms(tret)
    if state.recalled_memory:
        yield _ev("stage", stage="Recall", status="done",
                  detail=f"{len(state.recalled_memory)} memories")
    else:
        yield _ev("stage", stage="Recall", status="done", detail="none")
    yield _ev("stage", stage="Retrieval", status="done",
              detail=f"{len(state.sources)} sources")

    await _track_service(state)

    # Route is known once we see which tools produced sources.
    state.route_kind, state.route_label = _classify_route(state)
    yield _ev("route", kind=state.route_kind, label=state.route_label)

    # Inline rich blocks (checklist / offices / journey) so the unified chat
    # renders service workflows without a separate Services tab (W1). These are
    # small JSON payloads and are core to the answer, so they are sent even in
    # low-bandwidth mode — only the heavier flow diagram is gated below. (The
    # synthesized answer references "the checklist below", so suppressing it left
    # the user with a dangling promise and no checklist.)
    cl = state.meta.get("checklist")
    if cl:
        yield _ev("block", kind="checklist", data={
            "service": state.meta.get("service"),
            "items": cl.get("items", []),
        })
        if cl.get("journey"):
            yield _ev("block", kind="journey", data={"steps": cl["journey"]})
            if not state.low_bandwidth:
                yield _ev("block", kind="flow", data={
                    "title": state.meta.get("service", "Process"),
                    "steps": cl["journey"],
                })
    offices = state.meta.get("offices")
    if offices:
        yield _ev("block", kind="office", data={"offices": offices})
    visit_plan = state.meta.get("visit_plan")
    if visit_plan and visit_plan.get("available"):
        yield _ev("block", kind="visit_plan", data=visit_plan)
    svc = state.meta.get("service") or (state.routes[0].service if state.routes else None)
    if svc and state.verdict == "proceed":
        yield _ev("block", kind="schedule", data={
            "service": svc,
            "district": state.meta.get("district"),
            "interest_id": state.meta.get("interest_id"),
        })

    # Network optimization: skip the (heavier) sources payload in low-bandwidth mode.
    if state.sources and not state.low_bandwidth:
        yield _ev("sources", sources=state.sources)

    yield _ev("stage", stage="Response", status="running")
    tsyn = time.perf_counter()
    answer_parts: list[str] = []
    async for token in knowledge_agent.synthesize(state):
        answer_parts.append(token)
        yield _ev("token", content=token)
    state.answer = "".join(answer_parts).strip()
    state.timings["synth"] = _ms(tsyn)
    yield _ev("stage", stage="Response", status="done")

    from src.agents.verification import verify

    tv = time.perf_counter()
    vr = verify(state.answer, state.context)
    state.timings["verify"] = _ms(tv)
    grounded = bool(vr.get("grounded"))
    state.meta["verification"] = vr
    yield _ev("stage", stage="Verification", status="done",
              detail="grounded" if grounded else "verify fees with department")

    # One optional follow-up question, chosen deterministically. Emitted after
    # the answer so it reads as an offer to refine, never as a prerequisite.
    try:
        from src.agents import followup

        chosen = await followup.select(state)
        if chosen is not None:
            yield _ev("block", kind="followup_question",
                      data=chosen.to_dict(state.language))
            from src.agents.slots import mark_asked

            await mark_asked(state.session_id, chosen.id)
    except Exception as exc:  # pragma: no cover - a question must never break a turn
        log.debug(f"follow-up selection skipped: {exc}")

    state.timings["total"] = _ms(t0)
    yield _ev("done", answer=state.answer, verdict=state.verdict, timings=state.timings,
              route=state.route_label)

    # Memory distillation + telemetry after the client receives the answer —
    # keeps time-to-first-token and time-to-done low without dropping accuracy.
    # spawn (not create_task) retains a reference so the task isn't GC'd mid-flight.
    from src.infrastructure.tasks import spawn

    spawn(_post_turn(state, grounded), name="post_turn")


async def _post_turn(state: GraphState, grounded: bool | None) -> None:
    """Background: distill memory + record telemetry (does not block the SSE stream)."""
    try:
        await _save_memory(state)
    except Exception as exc:  # pragma: no cover
        log.debug(f"post_turn save_memory failed: {exc}")
    try:
        await _record(state, grounded)
    except Exception as exc:  # pragma: no cover
        log.debug(f"post_turn record failed: {exc}")


async def _record(state: GraphState, grounded: bool | None) -> None:
    """Record a turn-metrics row (cost · latency · route · drift). Fail-soft."""
    try:
        from src.infrastructure import telemetry

        # Prefer real provider token usage; fall back to a char→token estimate
        # (~4 chars/token) only when the provider didn't report usage.
        cost = 0.0
        if state.verdict == "proceed":
            from src.infrastructure.config import settings

            usage = state.meta.get("usage") or {}
            pt = usage.get("input_tokens") or (len(state.context) + len(state.message)) // 4
            ct = usage.get("output_tokens") or (len(state.answer) // 4)
            cost = telemetry.record_llm_call(
                provider="gemini", model=settings.gemini_chat_model,
                prompt_tokens=pt, completion_tokens=ct,
            )
        svc = state.routes[0].service if state.routes else None
        await telemetry.record_turn(
            user_id=state.user_id, session_id=state.session_id,
            route_kind=state.route_kind, route_label=state.route_label,
            language=state.language, verdict=state.verdict,
            timings_ms=state.timings, cost_usd=cost, grounded=grounded, service=svc,
        )
    except Exception as exc:  # pragma: no cover
        log.debug(f"telemetry record skipped: {exc}")


async def _track_service(state: GraphState) -> None:
    """Record service interest when a citizen searches a concrete government service."""
    if state.meta.get("interrupted") or state.verdict != "proceed":
        return
    svc = state.meta.get("service") or (state.routes[0].service if state.routes else None)
    if not svc or not state.user_id:
        return
    try:
        from src.services.citizen_service.service_tracker import track_interest

        row = await track_interest(
            state.user_id,
            svc,
            district=state.meta.get("district"),
            office=(state.meta.get("offices") or [{}])[0].get("name") if state.meta.get("offices") else None,
            session_id=state.session_id,
        )
        if row.get("id"):
            state.meta["interest_id"] = row["id"]
    except Exception as exc:  # pragma: no cover
        log.debug(f"track_service skipped: {exc}")


async def _save_memory(state: GraphState) -> None:
    """Distill durable facts from this turn (skipped on interrupted voice turns)."""
    if state.meta.get("interrupted"):
        return
    try:
        from src.memory.memory_ops import consolidate, distill
        from src.memory.stores import recent_turns

        turns = await recent_turns(state.session_id)
        turns.append({"role": "assistant", "content": state.answer})
        await distill(state.user_id, turns)
        await consolidate(state.user_id, state.session_id)
    except Exception as exc:  # pragma: no cover
        log.debug(f"save_memory skipped: {exc}")
