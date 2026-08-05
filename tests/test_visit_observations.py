"""Citizen visit reports and the posterior that replaces the seeded prior.

This is the loop that makes the synthetic timing data defensible, so the tests
focus on convergence behaviour and on the moment a row stops calling itself an
estimate.
"""

from __future__ import annotations

import uuid

import pytest

from src.infrastructure.db.store import get_store
from src.services.timing_service import catalog, estimator


@pytest.fixture(autouse=True)
async def clean_operations():
    """Isolate the shared operations table from other suites."""
    store = get_store()
    for table in (catalog.TABLE, estimator.OBSERVATIONS):
        for row in await store.list(table):
            await store.delete(table, row["id"])
    await catalog.seed_service_operations()


async def _report(service="passport", *, wait, district=None, outcome="completed", **kw):
    return await estimator.record_observation(
        f"guest-{uuid.uuid4()}", service,
        wait_minutes=wait, district=district, outcome=outcome, **kw,
    )


async def _row(service="passport"):
    rows = await get_store().list(catalog.TABLE, where={"service": service})
    return next(r for r in rows if not r.get("district"))


# ── Blending maths ────────────────────────────────────────────────────────────

def test_blend_returns_the_prior_when_there_is_no_evidence():
    assert estimator.blend(75.0, [], prior_weight=10) == 75.0


def test_one_observation_barely_moves_the_estimate():
    """A single outlier must not rewrite the number for a whole district."""
    result = estimator.blend(75.0, [300.0], prior_weight=10)
    assert 75.0 < result < 100.0


def test_many_consistent_observations_dominate_the_prior():
    result = estimator.blend(75.0, [20.0] * 50, prior_weight=10)
    assert result < 30.0


def test_blend_converges_toward_the_observed_mean():
    observations = [40.0] * 200
    assert estimator.blend(75.0, observations, prior_weight=10) == pytest.approx(40.0, abs=2.0)


def test_confidence_rises_with_the_sample_size():
    assert estimator.confidence_for(0, 5) == "low"
    assert estimator.confidence_for(6, 5) == "medium"
    assert estimator.confidence_for(25, 5) == "high"


# ── Recording ─────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_a_report_is_stored_and_shifts_the_estimate():
    before = (await _row())["avg_office_minutes"]

    await _report(wait=20)

    after = await _row()
    assert after["sample_size"] == 1
    assert after["avg_office_minutes"] < before


@pytest.mark.asyncio
async def test_absurd_wait_times_are_rejected():
    with pytest.raises(ValueError, match="wait_minutes"):
        await _report(wait=0)
    with pytest.raises(ValueError, match="wait_minutes"):
        await _report(wait=10_000)


@pytest.mark.asyncio
async def test_unknown_outcome_is_rejected():
    with pytest.raises(ValueError, match="outcome"):
        await _report(wait=30, outcome="vanished")


@pytest.mark.asyncio
async def test_turned_away_visits_do_not_count_as_wait_evidence():
    """Being sent home is a different signal and would understate the queue."""
    await _report(wait=5, outcome="turned_away")
    row = await _row()
    assert row["sample_size"] == 0


@pytest.mark.asyncio
async def test_partial_visits_do_count():
    await _report(wait=45, outcome="partial")
    assert (await _row())["sample_size"] == 1


# ── Promotion to observed ─────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_row_stays_a_prior_below_the_promotion_threshold():
    promote_at = catalog.catalog_meta()["promote_after_observations"]
    for _ in range(promote_at - 1):
        await _report(wait=30)

    row = await _row()
    assert row["source"] == catalog.SOURCE_PRIOR
    assert row["confidence"] == "low"


@pytest.mark.asyncio
async def test_row_is_promoted_once_enough_citizens_report():
    """The demo moment: the label stops saying 'estimate'."""
    promote_at = catalog.catalog_meta()["promote_after_observations"]
    for _ in range(promote_at):
        await _report(wait=30)

    row = await _row()
    assert row["source"] == catalog.SOURCE_OBSERVED
    assert row["sample_size"] == promote_at
    assert row["confidence"] in {"medium", "high"}


@pytest.mark.asyncio
async def test_promotion_changes_the_advisor_label():
    from datetime import date

    from src.services.timing_service import advisor

    promote_at = catalog.catalog_meta()["promote_after_observations"]
    for _ in range(promote_at):
        await _report(wait=30)

    plan = await advisor.plan_visit("passport", today=date(2026, 7, 8))

    assert plan.provenance == catalog.SOURCE_OBSERVED
    label = advisor.provenance_label(plan, "en")
    assert "citizen reports" in label
    assert "estimate" not in label.lower()


@pytest.mark.asyncio
async def test_official_data_is_never_overwritten_by_citizen_reports():
    row = await _row()
    await get_store().update(catalog.TABLE, row["id"], {
        "source": catalog.SOURCE_OFFICIAL, "avg_office_minutes": 42.0,
    })

    await _report(wait=200)

    refreshed = await _row()
    assert refreshed["source"] == catalog.SOURCE_OFFICIAL
    assert refreshed["avg_office_minutes"] == 42.0


# ── Convergence ───────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_repeated_recomputes_converge_rather_than_drift():
    """Anchoring to the original prior is what prevents runaway drift."""
    await _report(wait=20)
    await estimator.recompute("passport")
    first = (await _row())["avg_office_minutes"]

    for _ in range(5):
        await estimator.recompute("passport")

    assert (await _row())["avg_office_minutes"] == first


@pytest.mark.asyncio
async def test_the_original_prior_is_preserved_for_anchoring():
    before = (await _row())["avg_office_minutes"]
    await _report(wait=20)
    assert (await _row())["prior_office_minutes"] == before


# ── Weekday load ──────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_observed_weekday_load_averages_per_day():
    await _report(wait=100, visited_on="2026-07-06", weekday=0)
    await _report(wait=50, visited_on="2026-07-06", weekday=0)
    await _report(wait=30, visited_on="2026-07-08", weekday=2)

    load = await estimator.observed_weekday_load("passport")

    assert load["mon"] == 75.0
    assert load["wed"] == 30.0
    assert "fri" not in load


# ── API ───────────────────────────────────────────────────────────────────────

def _session(client):
    data = client.post("/citizens/guest").json()
    return data, {"Authorization": f"Bearer {data['token']}"}


def test_visit_report_endpoint_records_an_observation(client):
    _, headers = _session(client)

    resp = client.post("/services/visit-report", json={
        "service": "nic", "wait_minutes": 45, "district": "Kandy",
        "visited_on": "2026-07-08", "trips": 1, "outcome": "completed",
    }, headers=headers)

    assert resp.status_code == 200
    assert resp.json()["recorded"] is True


def test_visit_report_derives_the_weekday_from_the_date(client):
    _, headers = _session(client)
    client.post("/services/visit-report", json={
        "service": "welfare", "wait_minutes": 30, "visited_on": "2026-07-08",
    }, headers=headers)

    import anyio

    rows = anyio.run(estimator.observations_for, "welfare")
    assert rows and rows[-1]["weekday"] == 2  # 8 July 2026 is a Wednesday


def test_visit_report_rejects_a_malformed_date(client):
    _, headers = _session(client)
    resp = client.post("/services/visit-report", json={
        "service": "nic", "wait_minutes": 30, "visited_on": "yesterday",
    }, headers=headers)
    assert resp.status_code == 400


def test_visit_report_rejects_an_out_of_range_wait(client):
    _, headers = _session(client)
    resp = client.post("/services/visit-report", json={
        "service": "nic", "wait_minutes": 9999,
    }, headers=headers)
    assert resp.status_code == 422


def test_visit_report_requires_identity(client):
    resp = client.post("/services/visit-report", json={
        "service": "nic", "wait_minutes": 30,
    })
    assert resp.status_code in (401, 403)


def test_feedback_reminder_asks_for_wait_time(client):
    """The reminder must actually collect the data the loop depends on."""
    import anyio

    from src.services.citizen_service.service_tracker import process_due_reminders

    _, headers = _session(client)
    client.post("/services/reminders", json={
        "service": "passport", "remind_at": 1.0,
    }, headers=headers)
    anyio.run(process_due_reminders)

    notifications = client.get("/notifications", headers=headers).json()
    requests = [n for n in notifications
                if (n.get("meta") or {}).get("type") == "feedback_request"]
    assert requests
    assert requests[0]["meta"]["collect_wait_time"] is True
