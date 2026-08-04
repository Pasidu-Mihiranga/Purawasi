"""Admin timing intelligence: where the estimate and reality disagree."""

from __future__ import annotations

import uuid

import pytest

from src.infrastructure.db.store import get_store
from src.services.analytics_service.aggregator import timing_intelligence
from src.services.timing_service import catalog, estimator
from tests.conftest import admin_auth_headers


@pytest.fixture(autouse=True)
async def clean():
    store = get_store()
    for table in (catalog.TABLE, estimator.OBSERVATIONS):
        for row in await store.list(table):
            await store.delete(table, row["id"])
    await catalog.seed_service_operations()


async def _report(service, wait, **kw):
    await estimator.record_observation(
        f"guest-{uuid.uuid4()}", service, wait_minutes=wait, **kw
    )


@pytest.mark.asyncio
async def test_every_service_is_listed_with_its_provenance():
    report = await timing_intelligence()

    assert report["services"]
    assert all(r["source"] in {"synthetic_prior", "community_observed", "official"}
               for r in report["services"])


@pytest.mark.asyncio
async def test_untouched_services_are_counted_as_still_on_the_prior():
    report = await timing_intelligence()
    assert report["services_with_observed_data"] == 0
    assert report["services_still_on_prior"] == len(report["services"])


@pytest.mark.asyncio
async def test_disclaimer_names_the_unmeasured_rows():
    report = await timing_intelligence()
    assert "synthetic_prior" in report["disclaimer"]
    assert "not" in report["disclaimer"].lower()


@pytest.mark.asyncio
async def test_a_slow_office_surfaces_once_there_is_enough_evidence():
    promote_at = catalog.catalog_meta()["promote_after_observations"]
    # Consistently far slower than the seeded estimate.
    for _ in range(promote_at):
        await _report("passport", 240)

    report = await timing_intelligence()

    gap = next(r for r in report["biggest_gaps"] if r["service"] == "passport")
    assert gap["gap_ratio"] > 1.0
    assert gap["sample_size"] >= promote_at
    assert gap["source"] == catalog.SOURCE_OBSERVED


@pytest.mark.asyncio
async def test_thin_evidence_is_not_promoted_to_a_headline_gap():
    """One angry report must not put an office on the problem list."""
    await _report("passport", 400)

    report = await timing_intelligence()

    assert all(r["service"] != "passport" for r in report["biggest_gaps"])


@pytest.mark.asyncio
async def test_turned_away_visits_are_counted_separately():
    for _ in range(3):
        await _report("nic", 15, outcome="turned_away", district="Colombo")

    report = await timing_intelligence()

    assert report["turned_away"]
    assert report["turned_away"][0][0] == "nic / Colombo"
    assert report["turned_away"][0][1] == 3


@pytest.mark.asyncio
async def test_weekday_load_reflects_reported_visits():
    await _report("passport", 120, visited_on="2026-07-06", weekday=0)
    await _report("passport", 60, visited_on="2026-07-08", weekday=2)

    report = await timing_intelligence()

    assert report["observed_weekday_minutes"]["mon"] == 120.0
    assert report["observed_weekday_minutes"]["wed"] == 60.0


@pytest.mark.asyncio
async def test_filters_narrow_the_report():
    await _report("passport", 200, district="Kandy")

    report = await timing_intelligence(service="passport")

    assert {r["service"] for r in report["services"]} == {"passport"}


def test_timing_endpoint_requires_staff_access(client):
    assert client.get("/admin/analytics/timing").status_code in (401, 403)


def test_timing_endpoint_returns_the_report_for_staff(client):
    resp = client.get("/admin/analytics/timing", headers=admin_auth_headers())
    assert resp.status_code == 200
    body = resp.json()
    assert "services" in body
    assert "disclaimer" in body
