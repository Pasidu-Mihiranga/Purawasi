"""Reminder rules: what a citizen is told, when, and never twice.

Duplicate delivery is the failure mode that destroys trust in a reminder
system, so idempotency keys get as much attention here as the rules themselves.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from src.infrastructure.db.store import get_store, now_ts
from src.services.citizen_service import tasks as task_service
from src.services.notification_service import rules


@pytest.fixture
def user() -> str:
    return f"guest-{uuid.uuid4()}"


NOW = 1_785_000_000.0  # fixed clock so key generation is deterministic


def _task(**kw) -> dict:
    base = {
        "id": str(uuid.uuid4()), "user_id": "u1", "title": "Birth certificate",
        "status": "open", "kind": "document", "service": "passport",
        "priority": "high", "due_at": None, "created_at": NOW, "updated_at": NOW,
    }
    return {**base, **kw}


# ── Due tasks (the rule that finally reads due_at) ────────────────────────────

def test_task_due_within_the_horizon_is_reminded():
    task = _task(due_at=NOW + 3600)
    out = rules.due_task_reminders([task], NOW)
    assert len(out) == 1
    assert out[0].kind == rules.TASK_DUE
    assert "Due soon" in out[0].title


def test_overdue_task_is_flagged_as_overdue():
    task = _task(due_at=NOW - 5 * rules.DAY)
    out = rules.due_task_reminders([task], NOW)
    assert out[0].meta["overdue"] is True
    assert "Overdue" in out[0].title


def test_task_due_far_in_the_future_is_not_reminded():
    assert rules.due_task_reminders([_task(due_at=NOW + 10 * rules.DAY)], NOW) == []


def test_task_without_a_due_date_is_never_reminded():
    assert rules.due_task_reminders([_task(due_at=None)], NOW) == []


def test_completed_task_is_never_reminded():
    task = _task(due_at=NOW + 3600, status="completed")
    assert rules.due_task_reminders([task], NOW) == []


def test_due_reminder_key_is_stable_across_runs():
    """A worker restart must not re-send the same reminder."""
    task = _task(due_at=NOW + 3600)
    first = rules.due_task_reminders([task], NOW)[0]
    second = rules.due_task_reminders([task], NOW + 600)[0]
    assert first.idempotency_key == second.idempotency_key


def test_rescheduling_a_task_produces_a_new_key():
    early = rules.due_task_reminders([_task(id="t1", due_at=NOW + 3600)], NOW)[0]
    later = rules.due_task_reminders([_task(id="t1", due_at=NOW + 5 * rules.DAY)],
                                     NOW + 4 * rules.DAY)[0]
    assert early.idempotency_key != later.idempotency_key


# ── Visit preparation ─────────────────────────────────────────────────────────

def _track(children, **kw) -> dict:
    base = {"id": str(uuid.uuid4()), "user_id": "u1", "service": "passport",
            "status": "open", "kind": "service_track", "children": children,
            "created_at": NOW, "updated_at": NOW,
            "progress": {"total": len(children),
                         "done": sum(1 for c in children if c["status"] == "completed")}}
    return {**base, **kw}


def test_visit_prep_names_the_unchecked_documents():
    visit = {"id": "r1", "user_id": "u1", "service": "passport",
             "remind_at": NOW + 3600, "sent": False}
    track = _track([
        _task(title="Birth certificate", status="open"),
        _task(title="Photographs", status="open"),
        _task(title="NIC", status="completed"),
    ])

    out = rules.visit_prep_reminders([visit], [track], NOW)

    assert len(out) == 1
    assert out[0].meta["missing_count"] == 2
    assert "Birth certificate" in out[0].body
    assert "NIC" not in out[0].body


def test_visit_prep_is_silent_when_everything_is_checked():
    visit = {"id": "r1", "user_id": "u1", "service": "passport",
             "remind_at": NOW + 3600, "sent": False}
    track = _track([_task(title="NIC", status="completed")])
    assert rules.visit_prep_reminders([visit], [track], NOW) == []


def test_visit_prep_ignores_a_visit_far_away():
    visit = {"id": "r1", "user_id": "u1", "service": "passport",
             "remind_at": NOW + 10 * rules.DAY, "sent": False}
    track = _track([_task(status="open")])
    assert rules.visit_prep_reminders([visit], [track], NOW) == []


def test_visit_prep_ignores_an_already_sent_reminder():
    visit = {"id": "r1", "user_id": "u1", "service": "passport",
             "remind_at": NOW + 3600, "sent": True}
    track = _track([_task(status="open")])
    assert rules.visit_prep_reminders([visit], [track], NOW) == []


def test_visit_prep_only_counts_documents_not_journey_steps():
    visit = {"id": "r1", "user_id": "u1", "service": "passport",
             "remind_at": NOW + 3600, "sent": False}
    track = _track([
        _task(title="Birth certificate", kind="document", status="open"),
        _task(title="Submit at office", kind="step", status="open"),
    ])
    out = rules.visit_prep_reminders([visit], [track], NOW)
    assert out[0].meta["missing_count"] == 1


# ── Prerequisite lead times ───────────────────────────────────────────────────

def test_prerequisite_lead_warns_when_the_start_date_has_arrived():
    today = datetime.fromtimestamp(NOW, UTC).date()
    target = today + timedelta(days=3)
    track = _track([], service="birth_certificate",
                   target_date=datetime.combine(
                       target, datetime.min.time(), tzinfo=UTC).timestamp(),
                   lead_time_days=5)

    out = rules.prerequisite_lead_reminders([track], NOW, today=today)

    assert len(out) == 1
    assert out[0].kind == rules.PREREQUISITE_LEAD
    assert out[0].meta["late"] is True


def test_prerequisite_lead_is_quiet_when_there_is_time():
    today = datetime.fromtimestamp(NOW, UTC).date()
    target = today + timedelta(days=120)
    track = _track([], service="birth_certificate",
                   target_date=datetime.combine(
                       target, datetime.min.time(), tzinfo=UTC).timestamp(),
                   lead_time_days=3)
    assert rules.prerequisite_lead_reminders([track], NOW, today=today) == []


def test_prerequisite_lead_needs_both_a_target_and_a_lead_time():
    track_no_target = _track([], lead_time_days=5)
    track_no_lead = _track([], target_date=NOW + 5 * rules.DAY)
    assert rules.prerequisite_lead_reminders([track_no_target], NOW) == []
    assert rules.prerequisite_lead_reminders([track_no_lead], NOW) == []


# ── Stalled tracks ────────────────────────────────────────────────────────────

def test_stalled_track_is_nudged_after_a_fortnight():
    old = NOW - 20 * rules.DAY
    track = _track([_task(status="open", created_at=old, updated_at=old)],
                   created_at=old, updated_at=old)
    out = rules.stalled_track_reminders([track], NOW)
    assert len(out) == 1
    assert out[0].kind == rules.STALLED_TRACK


def test_recently_touched_track_is_left_alone():
    track = _track([_task(status="open", updated_at=NOW - rules.DAY)],
                   updated_at=NOW - rules.DAY)
    assert rules.stalled_track_reminders([track], NOW) == []


def test_finished_track_is_not_nudged():
    old = NOW - 30 * rules.DAY
    track = _track([_task(status="completed", created_at=old, updated_at=old)],
                   created_at=old, updated_at=old)
    track["progress"] = {"total": 1, "done": 1}
    assert rules.stalled_track_reminders([track], NOW) == []


# ── Weekly digest ─────────────────────────────────────────────────────────────

def test_digest_summarizes_open_work():
    track = _track([_task(status="open")])
    digest = rules.weekly_digest("u1", [track], [_task(status="open")], NOW)
    assert digest is not None
    assert digest.kind == rules.WEEKLY_DIGEST
    assert digest.meta["open_tasks"] == 1


def test_digest_is_skipped_when_there_is_nothing_to_report():
    assert rules.weekly_digest("u1", [], [], NOW) is None


def test_digest_key_is_one_per_iso_week():
    track = _track([_task(status="open")])
    tasks = [_task(status="open")]
    # Anchor on a Monday so "+2 days" is unambiguously the same ISO week.
    monday_ts = datetime(2026, 7, 6, 9, 0, tzinfo=UTC).timestamp()

    monday = rules.weekly_digest("u1", [track], tasks, monday_ts)
    same_week = rules.weekly_digest("u1", [track], tasks, monday_ts + 2 * rules.DAY)
    next_week = rules.weekly_digest("u1", [track], tasks, monday_ts + 9 * rules.DAY)

    assert monday.idempotency_key == same_week.idempotency_key
    assert monday.idempotency_key != next_week.idempotency_key


# ── Preferences ───────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_a_muted_reminder_type_is_not_collected(user):
    await get_store().insert("notification_preferences", {
        "user_id": user, "channels": {"muted_reminder_types": [rules.TASK_DUE]},
        "consent": True, "created_at": now_ts(),
    })
    await task_service.create_task(user, "Pay fee", due_at=now_ts() + 600)

    collected = await rules.collect_for_user(user)

    assert all(r.kind != rules.TASK_DUE for r in collected)


@pytest.mark.asyncio
async def test_all_types_are_enabled_by_default(user):
    await task_service.create_task(user, "Pay fee", due_at=now_ts() + 600)
    collected = await rules.collect_for_user(user)
    assert any(r.kind == rules.TASK_DUE for r in collected)


# ── End-to-end enqueueing ─────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_processing_enqueues_a_due_task_reminder_exactly_once(user):
    await task_service.create_task(user, "Pay the fee", service="passport",
                                   due_at=now_ts() + 600)

    first = await rules.process_task_reminders()
    second = await rules.process_task_reminders()

    assert first["enqueued"] >= 1
    # The second pass must find the outbox row already there.
    assert second["enqueued"] == 0
    assert second["skipped_existing"] >= 1


@pytest.mark.asyncio
async def test_enqueued_reminder_carries_its_type_in_meta(user):
    await task_service.create_task(user, "Pay the fee", service="passport",
                                   due_at=now_ts() + 600)
    await rules.process_task_reminders()

    rows = await get_store().list("notification_outbox", where={"user_id": user})

    assert rows
    assert any((r.get("meta") or {}).get("type") == rules.TASK_DUE for r in rows)


@pytest.mark.asyncio
async def test_one_failing_citizen_does_not_stop_the_run(user, monkeypatch):
    await task_service.create_task(user, "Pay the fee", due_at=now_ts() + 600)
    calls = {"n": 0}
    original = rules.collect_for_user

    async def _flaky(uid, **kw):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("transient store error")
        return await original(uid, **kw)

    monkeypatch.setattr(rules, "collect_for_user", _flaky)
    result = await rules.process_task_reminders()

    assert result["scanned_users"] >= 1  # completed rather than raising


# ── Snooze ────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_snooze_pushes_a_reminder_back(user):
    from src.services.citizen_service.service_tracker import schedule_reminder, snooze_reminder

    row = await schedule_reminder(user, "passport", now_ts() + 60)
    # Snapshot the scalar: the local store hands back the live row object, so
    # reading row["remind_at"] after the update would see the new value.
    original = float(row["remind_at"])

    snoozed = await snooze_reminder(row["id"], user, days=2)

    assert snoozed["remind_at"] > original + rules.DAY
    assert snoozed["sent"] is False


@pytest.mark.asyncio
async def test_snooze_is_owner_scoped(user):
    from src.services.citizen_service.service_tracker import schedule_reminder, snooze_reminder

    row = await schedule_reminder(user, "passport", now_ts() + 60)
    assert await snooze_reminder(row["id"], "guest-intruder") is None


@pytest.mark.asyncio
async def test_due_reminder_scan_is_bounded(user):
    """The per-minute cron must not grow into an unbounded table scan."""
    from src.services.citizen_service.service_tracker import (
        process_due_reminders,
        schedule_reminder,
    )

    for _ in range(5):
        await schedule_reminder(user, "passport", now_ts() - 60)

    # A limit of 2 must cap the work regardless of how many rows are due.
    sent = await process_due_reminders(limit=2)
    assert sent <= 2


def test_snooze_endpoint_is_owner_scoped(client):
    owner = client.post("/citizens/guest").json()
    owner_headers = {"Authorization": f"Bearer {owner['token']}"}
    intruder = client.post("/citizens/guest").json()
    intruder_headers = {"Authorization": f"Bearer {intruder['token']}"}
    reminder = client.post("/services/reminders", json={
        "service": "passport", "remind_at": now_ts() + 600,
    }, headers=owner_headers).json()

    resp = client.post("/services/reminders/snooze", json={
        "reminder_id": reminder["id"], "days": 1,
    }, headers=intruder_headers)

    assert resp.status_code == 404


def test_reminder_types_endpoint_lists_mutable_categories(client):
    resp = client.get("/services/reminders/types")
    assert resp.status_code == 200
    assert set(resp.json()["types"]) == set(rules.ALL_TYPES)
