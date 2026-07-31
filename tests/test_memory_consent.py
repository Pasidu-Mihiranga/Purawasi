"""Citizen memory consent, provenance, and deduplication tests."""

import asyncio

from src.memory.schemas import Fact
from src.memory.stores import add_fact


def _headers(client):
    data = client.post("/citizens/guest").json()
    return data, {"Authorization": f"Bearer {data['token']}"}


def test_memory_preferences_are_owner_scoped_and_disable_enrichment(client):
    data, headers = _headers(client)
    user_id = data["user_id"]

    assert client.get("/memory/preferences", headers=headers).json()["enabled"] is True
    disabled = client.put("/memory/preferences", json={"enabled": False}, headers=headers)
    assert disabled.status_code == 200
    assert disabled.json()["enabled"] is False

    inserted = asyncio.run(add_fact(Fact(user_id=user_id, text="Lives in Colombo")))
    assert inserted is False
    assert client.get(f"/memory/{user_id}", headers=headers).json()["facts"] == []

    intruder = client.post("/citizens/guest").json()
    assert client.put(
        "/memory/preferences", json={"enabled": True},
        headers={"Authorization": f"Bearer {intruder['token']}"},
    ).status_code == 200
    assert client.get("/memory/preferences", headers=headers).json()["enabled"] is False


def test_memory_facts_are_deduplicated_and_keep_provenance(client):
    data, headers = _headers(client)
    user_id = data["user_id"]
    fact = Fact(
        user_id=user_id, text="  My district is Kandy ", kind="profile",
        source="citizen_explicit", session_id="memory-test-session", confidence=0.95,
    )
    assert asyncio.run(add_fact(fact)) is True
    assert asyncio.run(add_fact(Fact(
        user_id=user_id, text="my district is kandy", kind="profile",
    ))) is False

    memory = client.get(f"/memory/{user_id}", headers=headers).json()
    assert len(memory["facts"]) == 1
    stored = memory["facts"][0]
    assert stored["source"] == "citizen_explicit"
    assert stored["confidence"] == 0.95
