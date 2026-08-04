"""Follow-up questions and conversation slots.

The value of this feature is entirely in its restraint, so most of these tests
assert what the engine must *not* do: never more than one question, never on
smalltalk or a refusal, never twice, and never persisting personal data without
memory consent.
"""

from __future__ import annotations

import uuid

import pytest

from src.agents import followup, slots
from src.agents.state import GraphState, Route
from src.infrastructure.db.store import get_store, now_ts


async def _session(user_id: str) -> str:
    session_id = f"sess-{uuid.uuid4()}"
    await get_store().insert("chat_sessions", {
        "id": session_id, "user_id": user_id, "title": "t",
        "kind": "text", "turn_count": 0, "created_at": now_ts(),
    })
    return session_id


async def _state(service: str = "passport", **kw) -> GraphState:
    user_id = kw.pop("user_id", f"guest-{uuid.uuid4()}")
    state = GraphState(
        message=kw.pop("message", "how do i get a passport"),
        user_id=user_id,
        session_id=await _session(user_id),
        **kw,
    )
    state.verdict = "proceed"
    if service:
        state.routes = [Route(service=service, node="service_agent")]
        state.meta["service"] = service
    return state


# ── Selection ─────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_a_service_answer_gets_one_question():
    state = await _state("passport")
    chosen = await followup.select(state)
    assert chosen is not None
    assert chosen.slot in slots.SLOTS


@pytest.mark.asyncio
async def test_highest_priority_applicable_question_wins():
    state = await _state("passport")
    chosen = await followup.select(state)
    # case_type (priority 10) beats district (20) and urgency (30).
    assert chosen.id == "case_type"


@pytest.mark.asyncio
async def test_no_question_on_smalltalk():
    state = await _state("passport")
    state.verdict = "smalltalk"
    assert await followup.select(state) is None


@pytest.mark.asyncio
async def test_no_question_when_out_of_scope():
    state = await _state("passport")
    state.verdict = "out_of_scope"
    assert await followup.select(state) is None


@pytest.mark.asyncio
async def test_no_question_on_a_cache_hit():
    state = await _state("passport")
    state.verdict = "cache_hit"
    assert await followup.select(state) is None


@pytest.mark.asyncio
async def test_no_question_after_an_injection_attempt():
    state = await _state("passport")
    state.meta["injection"] = True
    assert await followup.select(state) is None


@pytest.mark.asyncio
async def test_no_question_without_a_resolved_service():
    state = await _state(service=None, message="what is the weather")
    assert await followup.select(state) is None


@pytest.mark.asyncio
async def test_a_question_is_never_asked_twice():
    state = await _state("passport")
    first = await followup.select(state)
    await slots.mark_asked(state.session_id, first.id)

    second = await followup.select(state)

    assert second is not None
    assert second.id != first.id


@pytest.mark.asyncio
async def test_a_declined_question_is_never_re_asked():
    state = await _state("passport")
    first = await followup.select(state)
    await slots.mark_skipped(state.session_id, first.id)

    assert (await followup.select(state)).id != first.id


@pytest.mark.asyncio
async def test_a_filled_slot_is_not_asked_about():
    state = await _state("passport")
    await slots.set_slot(state.user_id, state.session_id, "case_type", "renewal")

    chosen = await followup.select(state)

    assert chosen is not None
    assert chosen.slot != "case_type"


@pytest.mark.asyncio
async def test_district_is_not_asked_when_already_known():
    state = await _state("passport")
    state.meta["district"] = "Kandy"
    await slots.mark_asked(state.session_id, "case_type")

    chosen = await followup.select(state)

    assert chosen.id != "district"


@pytest.mark.asyncio
async def test_case_type_is_not_asked_for_an_irrelevant_service():
    """Asking "first time or renewal?" about exam results is noise."""
    state = await _state("exams")
    chosen = await followup.select(state)
    assert chosen is None or chosen.id != "case_type"


@pytest.mark.asyncio
async def test_questions_run_out_gracefully():
    state = await _state("passport")
    for spec in followup.REGISTRY:
        await slots.mark_asked(state.session_id, spec.id)
    assert await followup.select(state) is None


# ── Localization ──────────────────────────────────────────────────────────────

def test_every_question_exists_in_all_supported_languages():
    for spec in followup.REGISTRY:
        for language in ("en", "si", "ta"):
            assert spec.question.get(language), f"{spec.id} missing {language}"
        for option in spec.options:
            for language in ("en", "si", "ta"):
                assert option.label.get(language), f"{spec.id}/{option.value} missing {language}"


def test_romanized_languages_do_not_switch_to_native_script():
    for spec in followup.REGISTRY:
        assert spec.question["singlish"] == spec.question["en"]
        assert spec.question["tanglish"] == spec.question["en"]


def test_serialization_falls_back_to_english_for_an_unknown_language():
    spec = followup.get("case_type")
    payload = spec.to_dict("fr")
    assert payload["question"] == spec.question["en"]


def test_every_option_value_is_valid_for_its_slot():
    """A chip the citizen taps must always be an accepted slot value."""
    for spec in followup.REGISTRY:
        for option in spec.options:
            assert slots.is_valid(spec.slot, option.value), (
                f"{spec.id}: '{option.value}' is not valid for slot {spec.slot}"
            )


def test_every_registry_slot_is_declared():
    for spec in followup.REGISTRY:
        assert spec.slot in slots.SLOTS


def test_registry_ids_and_priorities_are_unique():
    ids = [f.id for f in followup.REGISTRY]
    priorities = [f.priority for f in followup.REGISTRY]
    assert len(set(ids)) == len(ids)
    assert len(set(priorities)) == len(priorities)


# ── Slot storage and consent ──────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_slot_round_trips_within_a_session():
    user = f"guest-{uuid.uuid4()}"
    session = await _session(user)

    assert await slots.set_slot(user, session, "case_type", "lost") is True

    assert (await slots.get_slots(user, session))["case_type"] == "lost"


@pytest.mark.asyncio
async def test_invalid_slot_values_are_rejected():
    user = f"guest-{uuid.uuid4()}"
    session = await _session(user)
    assert await slots.set_slot(user, session, "case_type", "banana") is False
    assert await slots.set_slot(user, session, "not_a_slot", "x") is False


@pytest.mark.asyncio
async def test_durable_slots_are_not_persisted_without_memory_consent(monkeypatch):
    """Consent gate: no long-term write when the citizen disabled memory."""
    user = f"guest-{uuid.uuid4()}"
    session = await _session(user)

    async def _disabled(_user_id):
        return False

    monkeypatch.setattr("src.memory.stores.memory_enabled", _disabled)
    await slots.set_slot(user, session, "district", "Kandy")

    facts = await get_store().list("mem_facts", where={"user_id": user, "kind": "slot"})
    assert facts == []
    # It still works for this conversation.
    assert (await slots.get_slots(user, session))["district"] == "Kandy"


@pytest.mark.asyncio
async def test_durable_slots_persist_when_memory_is_enabled(monkeypatch):
    user = f"guest-{uuid.uuid4()}"
    session = await _session(user)

    async def _enabled(_user_id):
        return True

    monkeypatch.setattr("src.memory.stores.memory_enabled", _enabled)
    await slots.set_slot(user, session, "district", "Galle")

    facts = await get_store().list("mem_facts", where={"user_id": user, "kind": "slot"})
    assert any(f["text"] == "district=Galle" for f in facts)


@pytest.mark.asyncio
async def test_session_scoped_slots_never_reach_long_term_memory(monkeypatch):
    """case_type describes this errand, not the person — it must not persist."""
    user = f"guest-{uuid.uuid4()}"
    session = await _session(user)

    async def _enabled(_user_id):
        return True

    monkeypatch.setattr("src.memory.stores.memory_enabled", _enabled)
    await slots.set_slot(user, session, "case_type", "renewal")

    facts = await get_store().list("mem_facts", where={"user_id": user, "kind": "slot"})
    assert not any("case_type" in (f.get("text") or "") for f in facts)


@pytest.mark.asyncio
async def test_updating_a_durable_slot_replaces_rather_than_duplicates(monkeypatch):
    user = f"guest-{uuid.uuid4()}"
    session = await _session(user)

    async def _enabled(_user_id):
        return True

    monkeypatch.setattr("src.memory.stores.memory_enabled", _enabled)
    await slots.set_slot(user, session, "district", "Galle")
    await slots.set_slot(user, session, "district", "Matara")

    facts = await get_store().list("mem_facts", where={"user_id": user, "kind": "slot"})
    district_facts = [f for f in facts if (f.get("text") or "").startswith("district=")]
    assert len(district_facts) == 1
    assert district_facts[0]["text"] == "district=Matara"


# ── Slots reach the answer ────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_filled_slots_are_passed_into_synthesis_memory():
    from src.agents.nodes.knowledge_agent import _memory_text

    state = await _state("passport")
    state.meta["slots"] = {"case_type": "lost"}

    text = _memory_text(state)

    assert "case type: lost" in text


# ── API ───────────────────────────────────────────────────────────────────────

def _guest(client):
    data = client.post("/citizens/guest").json()
    return data, {"Authorization": f"Bearer {data['token']}"}


def test_followup_answer_is_recorded(client):
    guest, headers = _guest(client)
    session = client.post(
        "/chat/reset", json={"message": "", "user_id": guest["user_id"]}, headers=headers
    ).json()

    resp = client.post("/chat/followup", json={
        "session_id": session["session_id"], "follow_up_id": "case_type", "value": "renewal",
    }, headers=headers)

    assert resp.status_code == 200
    assert resp.json() == {"recorded": True, "skipped": False,
                           "slot": "case_type", "value": "renewal"}


def test_followup_can_be_declined(client):
    guest, headers = _guest(client)
    session = client.post(
        "/chat/reset", json={"message": "", "user_id": guest["user_id"]}, headers=headers
    ).json()

    resp = client.post("/chat/followup", json={
        "session_id": session["session_id"], "follow_up_id": "case_type",
    }, headers=headers)

    assert resp.status_code == 200
    assert resp.json()["skipped"] is True


def test_followup_rejects_an_invalid_value(client):
    guest, headers = _guest(client)
    session = client.post(
        "/chat/reset", json={"message": "", "user_id": guest["user_id"]}, headers=headers
    ).json()

    resp = client.post("/chat/followup", json={
        "session_id": session["session_id"], "follow_up_id": "case_type", "value": "banana",
    }, headers=headers)

    assert resp.status_code == 400


def test_followup_rejects_an_unknown_question(client):
    guest, headers = _guest(client)
    session = client.post(
        "/chat/reset", json={"message": "", "user_id": guest["user_id"]}, headers=headers
    ).json()

    resp = client.post("/chat/followup", json={
        "session_id": session["session_id"], "follow_up_id": "nope", "value": "x",
    }, headers=headers)

    assert resp.status_code == 404


def test_followup_is_owner_scoped(client):
    """A citizen must not be able to write slots into someone else's session."""
    owner, owner_headers = _guest(client)
    _, intruder_headers = _guest(client)
    session = client.post(
        "/chat/reset", json={"message": "", "user_id": owner["user_id"]}, headers=owner_headers
    ).json()

    resp = client.post("/chat/followup", json={
        "session_id": session["session_id"], "follow_up_id": "case_type", "value": "renewal",
    }, headers=intruder_headers)

    assert resp.status_code == 403


def test_chat_emits_at_most_one_followup_question(client):
    from tests.conftest import stream_chat

    events, _ = stream_chat(client, "How do I renew my passport?")

    questions = [e for e in events
                 if e.get("type") == "block" and e.get("kind") == "followup_question"]
    assert len(questions) <= 1
    if questions:
        payload = questions[0]["data"]
        assert payload["question"]
        assert "id" in payload and "slot" in payload
