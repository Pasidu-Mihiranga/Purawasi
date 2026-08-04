"""Service operations catalog + Sri Lankan working calendar.

The catalog seeds a *synthetic prior*, so these tests are mostly about
provenance discipline: the seed must be idempotent, must never downgrade an
estimate that real citizen reports have already improved, and must never
present itself as official data.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from src.services.timing_service import calendar, catalog

# ── Catalog shape and provenance ──────────────────────────────────────────────

def test_catalog_meta_declares_synthetic_provenance():
    meta = catalog.catalog_meta()
    assert meta["provenance"] == catalog.SOURCE_PRIOR
    assert meta["promote_after_observations"] >= 1
    assert meta["prior_weight"] >= 1


def test_every_catalogued_service_resolves_a_complete_prior():
    for service in catalog.known_services():
        prior = catalog.service_prior(service)
        on_site = prior["on_site"]
        # Defaults must fill any gap so the advisor never sees a missing field.
        for field in ("avg_minutes", "counter_open", "counter_close", "token_cutoff"):
            assert on_site.get(field) is not None, f"{service} missing on_site.{field}"
        assert prior["processing"]["normal_days"][0] is not None


def test_unknown_service_falls_back_to_defaults_not_an_error():
    prior = catalog.service_prior("no_such_service")
    assert prior["on_site"]["avg_minutes"] == catalog.defaults()["on_site"]["avg_minutes"]


def test_district_multiplier_scales_busy_districts_up():
    assert catalog.district_multiplier("Colombo") > 1.0
    assert catalog.district_multiplier("Monaragala") < 1.0
    # An unlisted district must be neutral rather than zero.
    assert catalog.district_multiplier("Nowhere") == 1.0
    assert catalog.district_multiplier(None) == 1.0


def test_prior_row_is_flagged_as_a_seeded_estimate():
    row = catalog._row_from_prior("passport", catalog.service_prior("passport"))
    assert row["source"] == catalog.SOURCE_PRIOR
    assert row["sample_size"] == 0
    assert row["confidence"] == "low"


# ── Seeding ───────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_seed_is_idempotent():
    """Re-seeding must never duplicate rows.

    The store is process-wide and API startup already seeds it, so this asserts
    on the invariant (row count is stable) rather than on how many rows this
    particular call happened to write.
    """
    from src.infrastructure.db.store import get_store

    store = get_store()
    await catalog.seed_service_operations()
    before = await store.count(catalog.TABLE)
    assert before > 0, "the catalog must seed at least one operations row"

    written = await catalog.seed_service_operations()

    assert written == 0, "re-seeding must not rewrite existing rows"
    assert await store.count(catalog.TABLE) == before


@pytest.mark.asyncio
async def test_forced_seed_never_downgrades_observed_data():
    """A row upgraded by real citizen reports must survive a forced re-seed."""
    from src.infrastructure.db.store import get_store

    await catalog.seed_service_operations()
    store = get_store()
    rows = await store.list(catalog.TABLE, where={"service": "passport"})
    national = next(r for r in rows if not r.get("district"))
    await store.update(catalog.TABLE, national["id"], {
        "source": catalog.SOURCE_OBSERVED,
        "sample_size": 42,
        "avg_office_minutes": 999.0,
    })

    await catalog.seed_service_operations(force=True)

    refreshed = await store.get(catalog.TABLE, national["id"])
    assert refreshed["source"] == catalog.SOURCE_OBSERVED
    assert refreshed["sample_size"] == 42
    assert refreshed["avg_office_minutes"] == 999.0


@pytest.mark.asyncio
async def test_get_operations_applies_district_scaling_to_the_national_row():
    await catalog.seed_service_operations()
    national = await catalog.get_operations("passport")
    colombo = await catalog.get_operations("passport", "Colombo")
    rural = await catalog.get_operations("passport", "Monaragala")
    assert colombo["avg_office_minutes"] > national["avg_office_minutes"]
    assert rural["avg_office_minutes"] < national["avg_office_minutes"]


@pytest.mark.asyncio
async def test_get_operations_returns_none_for_an_unknown_service():
    assert await catalog.get_operations("definitely_not_a_service") is None


# ── Working calendar ──────────────────────────────────────────────────────────

def test_calendar_is_marked_unverified_until_reconciled_with_the_gazette():
    """Guards the honesty contract: unverified dates must not be stated as fact."""
    assert calendar.is_verified() is False
    assert calendar.calendar_meta()["source_note"]


def test_weekend_days_close_government_offices():
    saturday = date(2026, 7, 4)
    sunday = date(2026, 7, 5)
    assert saturday.weekday() == 5 and sunday.weekday() == 6
    assert calendar.is_government_closed(saturday)
    assert calendar.is_government_closed(sunday)
    assert calendar.closure_reason(saturday) == "weekend"


def test_public_holiday_closes_government_offices():
    independence_day = date(2026, 2, 4)
    assert calendar.is_government_closed(independence_day)
    assert calendar.closure_reason(independence_day) == "Independence Day"


def test_holidays_carry_the_unverified_flag():
    found = calendar.holidays_on(date(2026, 2, 4))
    assert found and all(h.verified is False for h in found)


def test_next_working_day_skips_a_closure():
    saturday = date(2026, 7, 4)
    assert calendar.next_working_day(saturday) == date(2026, 7, 6)


def test_next_working_day_is_inclusive_when_already_open():
    monday = date(2026, 7, 6)
    assert calendar.next_working_day(monday) == monday
    assert calendar.next_working_day(monday, inclusive=False) == date(2026, 7, 7)


def test_add_working_days_skips_weekends():
    friday = date(2026, 7, 3)
    assert friday.weekday() == 4
    # +1 working day from Friday lands on Monday, not Saturday.
    assert calendar.add_working_days(friday, 1) == date(2026, 7, 6)
    assert calendar.add_working_days(friday, 3) == date(2026, 7, 8)


def test_working_days_between_excludes_closures():
    monday = date(2026, 7, 6)
    next_monday = date(2026, 7, 13)
    assert calendar.working_days_between(monday, next_monday) == 5


def test_post_holiday_day_is_detected():
    # Monday after a weekend is a backlog day.
    assert calendar.is_post_holiday(date(2026, 7, 6))
    # Mid-week is not.
    assert not calendar.is_post_holiday(date(2026, 7, 8))
    # A closed day is never itself a post-holiday working day.
    assert not calendar.is_post_holiday(date(2026, 7, 5))


def test_load_factor_surges_after_a_closure_and_at_month_start():
    seasonality = {
        "post_holiday_surge": 1.6,
        "month_start_surge": 1.3,
        "month_end_surge": 1.2,
        "peak_months": [],
    }
    first_monday = date(2026, 7, 6)
    factor, reasons = calendar.load_factor(first_monday, seasonality)
    assert factor > 1.0
    assert any("backlog" in r for r in reasons)


def test_load_factor_is_neutral_on_a_quiet_mid_month_day():
    seasonality = {
        "post_holiday_surge": 1.6,
        "month_start_surge": 1.3,
        "month_end_surge": 1.2,
        "peak_months": [],
    }
    quiet = date(2026, 7, 15)
    assert not calendar.is_post_holiday(quiet)
    factor, reasons = calendar.load_factor(quiet, seasonality)
    assert factor == 1.0
    assert reasons == []


def test_working_day_ordinal_counts_only_open_days():
    # 1 July 2026 is a Wednesday, so the 6th (Monday) is the 4th working day.
    assert calendar.working_day_ordinal(date(2026, 7, 1)) == 1
    assert calendar.working_day_ordinal(date(2026, 7, 6)) == 4


def test_add_working_days_never_lands_on_a_closed_day():
    start = date(2026, 1, 1)
    for offset in range(1, 40):
        landed = calendar.add_working_days(start, offset)
        assert not calendar.is_government_closed(landed)


def test_next_working_day_terminates_across_a_long_closure_run():
    # Sanity bound: the helper must always return an open day within the year.
    for offset in range(0, 60):
        day = date(2026, 4, 1) + timedelta(days=offset)
        assert not calendar.is_government_closed(calendar.next_working_day(day))
