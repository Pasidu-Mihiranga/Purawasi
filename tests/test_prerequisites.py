"""Prerequisite chains: checklist items that are themselves a whole service."""

from __future__ import annotations

import uuid
from datetime import date

import pytest

from src.services.citizen_service import prerequisites as prereq
from src.services.citizen_service import tasks as task_service
from src.services.timing_service import calendar as work_calendar


@pytest.fixture
def user() -> str:
    return f"guest-{uuid.uuid4()}"


# ── Config integrity ──────────────────────────────────────────────────────────

def test_every_mapping_points_at_a_real_checklist_item():
    """Stops this config from silently rotting when a checklist label changes."""
    from src.services.checklist_service.generator import base_checklist

    problems = []
    for service in (prereq._raw().get("prerequisites") or {}):
        labels = {
            prereq._normalize(item["label"])
            for item in base_checklist(service).get("items", [])
        }
        if not labels:
            problems.append(f"{service}: no base checklist")
            continue
        for entry in prereq.prerequisites_for(service):
            if prereq._normalize(entry.item) not in labels:
                problems.append(f"{service}: '{entry.item}' is not a checklist item")
    assert not problems, "prerequisite mappings out of sync with checklists: " + "; ".join(problems)


def test_every_issuing_service_has_its_own_checklist():
    from src.services.checklist_service.generator import base_checklist

    for service in (prereq._raw().get("prerequisites") or {}):
        for entry in prereq.prerequisites_for(service):
            assert base_checklist(entry.issued_by), (
                f"{entry.issued_by} is referenced but has no checklist"
            )


def test_lead_times_are_positive():
    for service in (prereq._raw().get("prerequisites") or {}):
        for entry in prereq.prerequisites_for(service):
            assert entry.lead_time_days > 0, f"{service}/{entry.item} has no lead time"


def test_prerequisite_config_declares_synthetic_provenance():
    assert prereq.meta()["provenance"] == "synthetic_prior"


# ── Resolution ────────────────────────────────────────────────────────────────

def test_resolve_item_matches_despite_case_and_punctuation():
    assert prereq.resolve_item("passport", "Birth certificate") is not None
    assert prereq.resolve_item("passport", "birth   CERTIFICATE!") is not None


def test_resolve_item_returns_none_for_an_ordinary_document():
    # Photographs are something you just bring; they are not a service.
    assert prereq.resolve_item("passport", "Photographs") is None


def test_resolve_item_returns_none_for_an_unmapped_service():
    assert prereq.resolve_item("exams", "Index number") is None


# ── Plan expansion ────────────────────────────────────────────────────────────

def test_plan_expands_a_known_chain():
    plan = prereq.build_plan("passport")
    services = {node.service for node in prereq.flatten(plan)}
    assert "birth_certificate" in services
    assert "nic" in services


def test_plan_respects_max_depth():
    plan = prereq.build_plan("foreign_employment")
    for node in prereq.flatten(plan):
        assert node.depth <= prereq.max_depth()


def test_plan_breaks_cycles():
    """passport -> nic -> ... must never revisit passport and recurse forever."""
    plan = prereq.build_plan("passport")
    for node in prereq.flatten(plan):
        chain_below = {n.service for n in prereq.flatten(node)}
        assert node.service not in chain_below, f"{node.service} appears under itself"


def test_plan_for_a_service_with_no_prerequisites_is_a_leaf():
    plan = prereq.build_plan("exams")
    assert plan.children == []
    assert prereq.critical_path_days(plan) == 0


def test_critical_path_takes_the_longest_branch_not_the_sum():
    """Prerequisites can be pursued in parallel, so the longest chain wins."""
    root = prereq.PlanNode(service="root", item=None, department=None,
                           lead_time_days=0, depth=0)
    short = prereq.PlanNode(service="short", item="a", department="d",
                            lead_time_days=3, depth=1)
    long_head = prereq.PlanNode(service="long", item="b", department="d",
                                lead_time_days=10, depth=1)
    long_tail = prereq.PlanNode(service="deep", item="c", department="d",
                                lead_time_days=4, depth=2)
    long_head.children = [long_tail]
    root.children = [short, long_head]

    # Longest chain is 10 + 4 = 14; the naive sum would be 3 + 10 + 4 = 17.
    assert prereq.critical_path_days(root) == 14


def test_critical_path_of_a_real_service_is_bounded_by_the_branch_sum():
    plan = prereq.build_plan("passport")
    total = prereq.critical_path_days(plan)
    every_lead_time = sum(n.lead_time_days for n in prereq.flatten(plan))
    assert 0 < total <= every_lead_time


def test_start_by_lands_on_a_working_day_before_the_target():
    target = date(2026, 9, 1)
    start = prereq.start_by(target, 5)
    assert start < target
    assert not work_calendar.is_government_closed(start)


def test_start_by_accounts_for_closures():
    """A 3-working-day lead time over a weekend must start earlier than 3 days."""
    target = date(2026, 7, 6)  # Monday
    start = prereq.start_by(target, 3)
    assert (target - start).days > 3


# ── Spawning nested tracks ────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_marking_a_prerequisite_missing_spawns_its_own_track(user):
    await task_service.instantiate_checklist(user, "passport", include_steps=False)
    detail = await task_service.get_track(user, (await task_service.list_tracks(user))[0]["id"])
    birth_cert = next(d for d in detail["documents"] if "Birth certificate" in d["title"])

    spawned = await prereq.spawn_prerequisite_track(user, birth_cert["id"])

    assert spawned is not None
    assert spawned["service"] == "birth_certificate"
    assert spawned["prerequisite_of"] == birth_cert["id"]
    assert spawned["documents"], "the spawned track carries its own checklist"


@pytest.mark.asyncio
async def test_marking_an_ordinary_document_missing_spawns_nothing(user):
    await task_service.instantiate_checklist(user, "passport", include_steps=False)
    detail = await task_service.get_track(user, (await task_service.list_tracks(user))[0]["id"])
    photos = next(d for d in detail["documents"] if "Photograph" in d["title"])

    assert await prereq.spawn_prerequisite_track(user, photos["id"]) is None
    assert len(await task_service.list_tracks(user)) == 1


@pytest.mark.asyncio
async def test_spawning_twice_reuses_the_existing_track(user):
    await task_service.instantiate_checklist(user, "passport", include_steps=False)
    detail = await task_service.get_track(user, (await task_service.list_tracks(user))[0]["id"])
    birth_cert = next(d for d in detail["documents"] if "Birth certificate" in d["title"])

    first = await prereq.spawn_prerequisite_track(user, birth_cert["id"])
    second = await prereq.spawn_prerequisite_track(user, birth_cert["id"])

    assert first["id"] == second["id"]
    assert len([t for t in await task_service.list_tracks(user)
                if t["service"] == "birth_certificate"]) == 1


@pytest.mark.asyncio
async def test_spawn_is_owner_scoped(user):
    await task_service.instantiate_checklist(user, "passport", include_steps=False)
    detail = await task_service.get_track(user, (await task_service.list_tracks(user))[0]["id"])
    birth_cert = next(d for d in detail["documents"] if "Birth certificate" in d["title"])

    assert await prereq.spawn_prerequisite_track("guest-intruder", birth_cert["id"]) is None


@pytest.mark.asyncio
async def test_blocked_items_lists_open_prerequisites(user):
    await task_service.instantiate_checklist(user, "passport", include_steps=False)

    blocked = await prereq.blocked_items(user, "passport")

    items = {b["issued_by"] for b in blocked}
    assert "birth_certificate" in items
    assert all(b["lead_time_days"] > 0 for b in blocked)


@pytest.mark.asyncio
async def test_completed_items_are_not_reported_as_blocked(user):
    await task_service.instantiate_checklist(user, "passport", include_steps=False)
    detail = await task_service.get_track(user, (await task_service.list_tracks(user))[0]["id"])
    birth_cert = next(d for d in detail["documents"] if "Birth certificate" in d["title"])
    await task_service.set_task_status(birth_cert["id"], user, "completed")

    blocked = await prereq.blocked_items(user, "passport")

    assert "birth_certificate" not in {b["issued_by"] for b in blocked}


# ── API surface ───────────────────────────────────────────────────────────────

def _session(client):
    data = client.post("/citizens/guest").json()
    return data, {"Authorization": f"Bearer {data['token']}"}


def test_plan_endpoint_returns_chain_and_disclaimer(client):
    _, headers = _session(client)

    resp = client.get("/me/services/passport/plan", headers=headers)

    assert resp.status_code == 200
    body = resp.json()
    assert body["critical_path_working_days"] > 0
    assert body["prerequisites"]
    assert body["provenance"] == "synthetic_prior"
    assert "estimate" in body["disclaimer"].lower()


def test_plan_endpoint_adds_start_by_dates_for_a_target(client):
    _, headers = _session(client)

    resp = client.get(
        "/me/services/passport/plan", params={"target_date": "2026-09-01"}, headers=headers
    )

    body = resp.json()
    assert body["target_date"] == "2026-09-01"
    assert all("start_by" in step for step in body["prerequisites"])
    assert all(step["start_by"] < "2026-09-01" for step in body["prerequisites"])


def test_plan_endpoint_rejects_a_malformed_date(client):
    _, headers = _session(client)
    resp = client.get(
        "/me/services/passport/plan", params={"target_date": "next tuesday"}, headers=headers
    )
    assert resp.status_code == 400


def test_mark_missing_endpoint_spawns_a_track(client):
    _, headers = _session(client)
    client.post("/me/checklists/passport/instantiate", headers=headers)
    tracks = client.get("/me/tracks", headers=headers).json()
    track_id = next(t["id"] for t in tracks if t["service"] == "passport")
    detail = client.get(f"/me/tracks/{track_id}", headers=headers).json()
    birth_cert = next(d for d in detail["documents"] if "Birth certificate" in d["title"])

    resp = client.post(f"/me/tasks/{birth_cert['id']}/mark-missing", headers=headers)

    assert resp.status_code == 200
    body = resp.json()
    assert body["spawned"] is True
    assert body["track"]["service"] == "birth_certificate"
