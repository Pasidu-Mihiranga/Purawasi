"""Visit advisor: when to go, how long it takes, and what closes the office.

The advisor emits numbers a citizen will act on, so most of these tests are
about the honesty contract rather than arithmetic: an estimate must never be
presented as an official commitment, and it must never enter the answer's
source citations.
"""

from __future__ import annotations

from datetime import date

import pytest

from src.services.timing_service import advisor, catalog


@pytest.fixture(autouse=True)
async def seeded():
    """Give every test a pristine set of prior rows.

    The relational store is process-wide, and other suites deliberately promote
    rows to `community_observed` to prove the seeder will not downgrade them. So
    clear the table first rather than re-seeding over that state.
    """
    from src.infrastructure.db.store import get_store

    store = get_store()
    for row in await store.list(catalog.TABLE):
        await store.delete(catalog.TABLE, row["id"])
    await catalog.seed_service_operations()


# ── Shape ─────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_plan_for_a_known_service_is_populated():
    plan = await advisor.plan_visit("passport", today=date(2026, 7, 8))

    assert plan.available is True
    assert plan.recommended_days
    assert plan.arrive_by and plan.token_cutoff
    assert plan.expected_on_site_minutes
    assert plan.expected_total_days


@pytest.mark.asyncio
async def test_plan_for_an_unknown_service_is_unavailable_not_an_error():
    plan = await advisor.plan_visit("not_a_service")
    assert plan.available is False
    assert plan.disclaimer


@pytest.mark.asyncio
async def test_recommended_days_are_open_days_only():
    plan = await advisor.plan_visit("passport", today=date(2026, 7, 8))
    for day in plan.recommended_days:
        assert day.open is True
        assert day.closure_reason is None


@pytest.mark.asyncio
async def test_recommended_days_are_ordered_quietest_first():
    plan = await advisor.plan_visit("passport", today=date(2026, 7, 8))
    scores = [d.crowd_score for d in plan.recommended_days]
    assert scores == sorted(scores)


@pytest.mark.asyncio
async def test_busiest_and_quietest_weekdays_are_distinct():
    plan = await advisor.plan_visit("passport", today=date(2026, 7, 8))
    # Passport crowding peaks Monday/Friday and dips midweek.
    assert "Monday" in plan.busiest_weekdays
    assert "Wednesday" in plan.quietest_weekdays
    assert not set(plan.busiest_weekdays) & set(plan.quietest_weekdays)


@pytest.mark.asyncio
async def test_district_scaling_changes_the_expected_time():
    colombo = await advisor.plan_visit("passport", "Colombo", today=date(2026, 7, 8))
    rural = await advisor.plan_visit("passport", "Monaragala", today=date(2026, 7, 8))
    assert colombo.expected_on_site_minutes[0] > rural.expected_on_site_minutes[0]


# ── Honesty contract ──────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_seeded_data_is_labelled_as_an_estimate_not_official():
    plan = await advisor.plan_visit("passport", today=date(2026, 7, 8))
    assert plan.provenance == catalog.SOURCE_PRIOR
    label = advisor.provenance_label(plan, "en")
    assert "estimate" in label.lower()
    assert "official" not in label.lower()


@pytest.mark.asyncio
async def test_disclaimer_is_present_in_all_three_languages():
    for language in ("en", "si", "ta"):
        plan = await advisor.plan_visit("passport", today=date(2026, 7, 8), language=language)
        assert plan.disclaimer
        assert plan.disclaimer == advisor.DISCLAIMERS[language]


@pytest.mark.asyncio
async def test_provenance_label_is_translated():
    plan = await advisor.plan_visit("passport", today=date(2026, 7, 8))
    labels = {advisor.provenance_label(plan, lang) for lang in ("en", "si", "ta")}
    assert len(labels) == 3, "each language must have its own label"


@pytest.mark.asyncio
async def test_unverified_calendar_is_disclosed_in_the_warnings():
    plan = await advisor.plan_visit("passport", today=date(2026, 7, 8))
    assert plan.calendar_verified is False
    assert any("not yet confirmed" in w for w in plan.warnings)


@pytest.mark.asyncio
async def test_closures_are_hedged_while_the_calendar_is_unverified():
    """An unconfirmed holiday must read as 'likely closed', never as fact."""
    plan = await advisor.plan_visit("passport", today=date(2026, 2, 1), horizon_days=10)
    closure_warnings = [w for w in plan.warnings if "Independence Day" in w]
    assert closure_warnings
    assert all(w.startswith("Likely closed") for w in closure_warnings)


@pytest.mark.asyncio
async def test_observed_data_is_labelled_by_sample_size():
    from src.infrastructure.db.store import get_store

    store = get_store()
    rows = await store.list(catalog.TABLE, where={"service": "nic"})
    national = next(r for r in rows if not r.get("district"))
    await store.update(catalog.TABLE, national["id"], {
        "source": catalog.SOURCE_OBSERVED, "sample_size": 23,
    })

    plan = await advisor.plan_visit("nic", today=date(2026, 7, 8))

    assert plan.provenance == catalog.SOURCE_OBSERVED
    assert "23" in advisor.provenance_label(plan, "en")


# ── Target-date advice ────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_a_target_on_a_closed_day_is_flagged_with_the_next_open_day():
    plan = await advisor.plan_visit(
        "passport", today=date(2026, 2, 2), target=date(2026, 2, 4), horizon_days=10
    )
    warning = next(w for w in plan.warnings if "2026-02-04" in w and "next open day" in w)
    assert "2026-02-05" in warning


@pytest.mark.asyncio
async def test_a_target_on_a_busy_day_explains_why():
    # First working Monday of a month is both post-closure and month-start.
    plan = await advisor.plan_visit(
        "vehicle_registration", today=date(2026, 6, 1), target=date(2026, 6, 1)
    )
    assert any("2026-06-01" in w and "busier" in w or "backlog" in w for w in plan.warnings)


@pytest.mark.asyncio
async def test_token_cutoff_is_always_warned_about():
    plan = await advisor.plan_visit("passport", today=date(2026, 7, 8))
    assert any("tokens" in w for w in plan.warnings)


@pytest.mark.asyncio
async def test_online_alternative_is_surfaced_when_it_saves_a_trip():
    plan = await advisor.plan_visit("vehicle_registration", today=date(2026, 7, 8))
    assert plan.online_alternative.get("available") is True
    assert any("online" in w.lower() for w in plan.warnings)


# ── Text rendering for messaging channels ─────────────────────────────────────

@pytest.mark.asyncio
async def test_render_text_carries_the_key_facts_and_the_disclaimer():
    plan = await advisor.plan_visit("passport", today=date(2026, 7, 8))

    text = advisor.render_text(plan, "en")

    assert "Best day soon" in text
    assert "arrive by" in text.lower()
    assert plan.disclaimer in text


@pytest.mark.asyncio
async def test_render_text_is_empty_for_an_unavailable_plan():
    plan = await advisor.plan_visit("not_a_service")
    assert advisor.render_text(plan) == ""


@pytest.mark.asyncio
async def test_render_text_is_localized():
    for language in ("si", "ta"):
        plan = await advisor.plan_visit("passport", today=date(2026, 7, 8), language=language)
        text = advisor.render_text(plan, language)
        assert advisor.DISCLAIMERS[language] in text


# ── Integration with the service agent ────────────────────────────────────────

@pytest.mark.asyncio
async def test_service_agent_attaches_a_plan_without_citing_it_as_a_source():
    """The core honesty rule: timing guidance is never evidence."""
    from src.agents.nodes.service_agent import gather_service_context
    from src.agents.state import GraphState, Route

    state = GraphState(message="how do i get a passport", user_id="u1", session_id="s1")
    state.routes = [Route(service="passport", node="service_agent")]

    await gather_service_context(state)

    assert state.meta.get("visit_plan"), "the plan must be attached for the UI block"
    assert state.meta.get("visit_plan_text"), "text channels need the flattened form"
    # Sources feed citations; a planning estimate must never appear there.
    assert all("timing" not in str(s).lower() for s in state.sources)
    assert all(s.get("source") == "official" for s in state.sources)


@pytest.mark.asyncio
async def test_context_marks_timing_as_not_official():
    from src.agents.nodes.service_agent import gather_service_context
    from src.agents.state import GraphState, Route

    state = GraphState(message="passport please", user_id="u2", session_id="s2")
    state.routes = [Route(service="passport", node="service_agent")]

    await gather_service_context(state)

    # The key name itself tells the model what it is looking at.
    assert "visit_timing_estimate_not_official" in state.context


@pytest.mark.asyncio
async def test_service_agent_survives_an_advisor_failure(monkeypatch):
    """Timing is enrichment: if it breaks, the checklist answer must still work."""
    from src.agents.nodes import service_agent
    from src.agents.state import GraphState, Route

    async def _boom(*args, **kwargs):
        raise RuntimeError("operations store unavailable")

    monkeypatch.setattr("src.services.timing_service.advisor.plan_visit", _boom)

    state = GraphState(message="passport", user_id="u3", session_id="s3")
    state.routes = [Route(service="passport", node="service_agent")]
    await service_agent.gather_service_context(state)

    assert state.meta.get("checklist"), "the checklist must survive a timing failure"
    assert "visit_plan" not in state.meta


def test_channel_helper_appends_plan_text_for_text_only_providers():
    from src.agents.state import GraphState
    from src.api.routers.channel_webhooks import append_block_text

    state = GraphState(message="x", user_id="u", session_id="s")
    state.meta["visit_plan_text"] = "Planning your visit\n- Best day soon: Wednesday"

    out = append_block_text("Here is your checklist.", state)

    assert out.startswith("Here is your checklist.")
    assert "Best day soon" in out


def test_channel_helper_is_a_noop_without_a_plan():
    from src.agents.state import GraphState
    from src.api.routers.channel_webhooks import append_block_text

    state = GraphState(message="x", user_id="u", session_id="s")
    assert append_block_text("Answer.", state) == "Answer."
