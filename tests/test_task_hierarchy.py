"""Two-level citizen task hierarchy: service tracks and their checklists."""

from __future__ import annotations

import uuid

import pytest

from src.services.citizen_service import tasks as task_service


@pytest.fixture
def user() -> str:
    """A distinct owner per test so the shared in-memory store stays isolated."""
    return f"guest-{uuid.uuid4()}"


# ── Track creation ────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_instantiate_creates_one_track_with_children(user):
    created = await task_service.instantiate_checklist(user, "passport")

    tracks = await task_service.list_tracks(user)
    assert len(tracks) == 1, "a service must produce exactly one track"
    track = tracks[0]
    assert track["kind"] == task_service.KIND_TRACK
    assert track["parent_task_id"] is None
    assert track["service"] == "passport"
    children = [row for row in created if row["id"] != track["id"]]
    assert children, "the track must have checklist children"
    assert all(row["parent_task_id"] == track["id"] for row in children)


@pytest.mark.asyncio
async def test_track_separates_documents_from_journey_steps(user):
    await task_service.instantiate_checklist(user, "passport")
    track_id = (await task_service.list_tracks(user))[0]["id"]

    detail = await task_service.get_track(user, track_id)

    assert detail["documents"], "checklist items become document children"
    assert detail["steps"], "journey entries become step children"
    assert all(c["kind"] == task_service.KIND_DOCUMENT for c in detail["documents"])
    assert all(c["kind"] == task_service.KIND_STEP for c in detail["steps"])


@pytest.mark.asyncio
async def test_required_items_are_high_priority(user):
    await task_service.instantiate_checklist(user, "passport")
    detail = await task_service.get_track(user, (await task_service.list_tracks(user))[0]["id"])

    nic = next(d for d in detail["documents"] if "National Identity Card" in d["title"])
    assert nic["priority"] == "high"


@pytest.mark.asyncio
async def test_steps_can_be_excluded(user):
    await task_service.instantiate_checklist(user, "passport", include_steps=False)
    detail = await task_service.get_track(user, (await task_service.list_tracks(user))[0]["id"])
    assert detail["documents"]
    assert detail["steps"] == []


@pytest.mark.asyncio
async def test_two_services_produce_two_independent_tracks(user):
    await task_service.instantiate_checklist(user, "passport")
    await task_service.instantiate_checklist(user, "nic")

    tracks = await task_service.list_tracks(user)
    assert {t["service"] for t in tracks} == {"passport", "nic"}
    passport, nic = (next(t for t in tracks if t["service"] == s) for s in ("passport", "nic"))
    assert not set(c["id"] for c in passport["children"]) & set(c["id"] for c in nic["children"])


# ── Idempotency ───────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_reinstantiating_adds_nothing_and_reuses_the_track(user):
    await task_service.instantiate_checklist(user, "passport")
    before = await task_service.list_tracks(user)

    second = await task_service.instantiate_checklist(user, "passport")

    after = await task_service.list_tracks(user)
    assert second == [], "a repeat call must create no rows"
    assert len(after) == 1
    assert after[0]["id"] == before[0]["id"]
    assert len(after[0]["children"]) == len(before[0]["children"])


@pytest.mark.asyncio
async def test_legacy_flat_tasks_are_not_duplicated_by_a_track(user):
    """An upgraded deployment must not re-add items a citizen already has."""
    await task_service.create_task(
        user, "National Identity Card (NIC)",
        service="passport", checklist_item="National Identity Card (NIC)",
        kind=task_service.KIND_DOCUMENT,
    )

    await task_service.instantiate_checklist(user, "passport")

    titles = [t["title"] for t in await task_service.list_tasks(user)]
    assert titles.count("National Identity Card (NIC)") == 1


# ── Progress rollup ───────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_progress_counts_completed_children(user):
    await task_service.instantiate_checklist(user, "passport", include_steps=False)
    track_id = (await task_service.list_tracks(user))[0]["id"]
    detail = await task_service.get_track(user, track_id)
    assert detail["progress"]["done"] == 0
    assert detail["progress"]["percent"] == 0

    await task_service.set_task_status(detail["documents"][0]["id"], user, "completed")

    refreshed = await task_service.get_track(user, track_id)
    assert refreshed["progress"]["done"] == 1
    assert refreshed["progress"]["percent"] > 0


@pytest.mark.asyncio
async def test_track_is_ready_to_complete_only_when_required_items_are_done(user):
    await task_service.instantiate_checklist(user, "passport", include_steps=False)
    track_id = (await task_service.list_tracks(user))[0]["id"]
    detail = await task_service.get_track(user, track_id)
    assert detail["progress"]["ready_to_complete"] is False

    for doc in detail["documents"]:
        if doc["priority"] == "high":
            await task_service.set_task_status(doc["id"], user, "completed")

    refreshed = await task_service.get_track(user, track_id)
    assert refreshed["progress"]["required_remaining"] == 0
    assert refreshed["progress"]["ready_to_complete"] is True


@pytest.mark.asyncio
async def test_completing_a_child_never_auto_completes_the_track(user):
    """Closing the track is the citizen's decision, not a side effect."""
    await task_service.instantiate_checklist(user, "passport", include_steps=False)
    track_id = (await task_service.list_tracks(user))[0]["id"]
    detail = await task_service.get_track(user, track_id)

    for doc in detail["documents"]:
        await task_service.set_task_status(doc["id"], user, "completed")

    refreshed = await task_service.get_track(user, track_id)
    assert refreshed["status"] == "open"
    assert refreshed["progress"]["ready_to_complete"] is True


@pytest.mark.asyncio
async def test_next_action_prefers_a_required_open_item(user):
    await task_service.instantiate_checklist(user, "passport", include_steps=False)
    track_id = (await task_service.list_tracks(user))[0]["id"]

    detail = await task_service.get_track(user, track_id)

    assert detail["next_action"] is not None
    assert detail["next_action"]["priority"] == "high"
    assert detail["next_action"]["status"] == "open"


# ── Cascades ──────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_completing_a_track_cascades_to_open_children(user):
    await task_service.instantiate_checklist(user, "passport")
    track_id = (await task_service.list_tracks(user))[0]["id"]

    await task_service.set_task_status(track_id, user, "completed")

    detail = await task_service.get_track(user, track_id)
    assert detail["status"] == "completed"
    assert all(c["status"] == "completed" for c in detail["children"])


@pytest.mark.asyncio
async def test_deleting_a_track_removes_its_children(user):
    await task_service.instantiate_checklist(user, "passport")
    track_id = (await task_service.list_tracks(user))[0]["id"]

    assert await task_service.delete_task(track_id, user) is True

    assert await task_service.list_tracks(user) == []
    assert await task_service.list_tasks(user) == []


@pytest.mark.asyncio
async def test_deleting_one_child_leaves_the_track_intact(user):
    await task_service.instantiate_checklist(user, "passport", include_steps=False)
    track_id = (await task_service.list_tracks(user))[0]["id"]
    detail = await task_service.get_track(user, track_id)
    doomed = detail["documents"][0]

    await task_service.delete_task(doomed["id"], user)

    refreshed = await task_service.get_track(user, track_id)
    assert refreshed["status"] == "open"
    assert doomed["id"] not in [c["id"] for c in refreshed["children"]]


# ── Structural guards ─────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_nesting_is_capped_at_two_levels(user):
    await task_service.instantiate_checklist(user, "passport", include_steps=False)
    track_id = (await task_service.list_tracks(user))[0]["id"]
    child = (await task_service.get_track(user, track_id))["documents"][0]

    with pytest.raises(ValueError, match="two levels"):
        await task_service.create_task(
            user, "Grandchild", parent_task_id=child["id"], kind=task_service.KIND_DOCUMENT,
        )


@pytest.mark.asyncio
async def test_a_task_cannot_be_parented_to_another_citizens_track(user):
    await task_service.instantiate_checklist(user, "passport")
    track_id = (await task_service.list_tracks(user))[0]["id"]

    with pytest.raises(ValueError, match="Parent task not found"):
        await task_service.create_task(
            "guest-someone-else", "Injected", parent_task_id=track_id,
        )


@pytest.mark.asyncio
async def test_unknown_kind_is_rejected(user):
    with pytest.raises(ValueError, match="Unsupported task kind"):
        await task_service.create_task(user, "Bad", kind="not_a_kind")


# ── Action center payload ─────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_action_center_exposes_tracks_without_breaking_the_flat_list(user):
    await task_service.instantiate_checklist(user, "passport", include_steps=False)

    payload = await task_service.action_center(user)

    assert payload["tracks"], "tracks are the new grouped view"
    # The flat list is what existing clients read; it must still be populated.
    assert payload["tasks"], "flat task list must remain for backwards compatibility"
    # The track row itself is not an actionable item.
    assert all(t["kind"] != task_service.KIND_TRACK for t in payload["next_actions"])
    assert payload["open_task_count"] == len(
        [t for t in payload["tasks"]
         if t["status"] == "open" and t["kind"] != task_service.KIND_TRACK]
    )


@pytest.mark.asyncio
async def test_standalone_tasks_are_listed_separately_from_tracks(user):
    await task_service.instantiate_checklist(user, "passport", include_steps=False)
    await task_service.create_task(user, "Call the office", kind=task_service.KIND_CUSTOM)

    payload = await task_service.action_center(user)

    assert [t["title"] for t in payload["standalone_tasks"]] == ["Call the office"]


@pytest.mark.asyncio
async def test_get_track_is_owner_scoped(user):
    await task_service.instantiate_checklist(user, "passport")
    track_id = (await task_service.list_tracks(user))[0]["id"]

    assert await task_service.get_track("guest-intruder", track_id) is None
