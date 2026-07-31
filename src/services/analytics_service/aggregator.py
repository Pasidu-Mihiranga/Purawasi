"""Process Analytics + Feedback Intelligence (plan §5, §8.2, §14).

Aggregates ``analytics_events`` and ``feedback`` into bottleneck and sentiment
views for the institution dashboard. Runs inline or as an Arq job.
"""

from __future__ import annotations

import re
import time
from collections import Counter, defaultdict
from collections.abc import Awaitable, Callable
from typing import Any

from src.infrastructure.db.store import get_store, now_ts

EVENTS = "analytics_events"
FEEDBACK = "feedback"
EVENT_SCHEMA_VERSION = 1
DEMAND_EVENTS = frozenset({"service_query", "service_search"})
_EVENT_TYPE_RE = re.compile(r"^[a-z][a-z0-9_.-]{1,79}$")


def _in_window(row: dict, *, start: float | None, end: float | None,
               service: str | None = None, district: str | None = None,
               source: str | None = None) -> bool:
    ts = float(row.get("created_at") or row.get("ts") or 0)
    if start is not None and ts < start:
        return False
    if end is not None and ts >= end:
        return False
    if service and row.get("service") != service:
        return False
    if district and row.get("district") != district:
        return False
    if source and row.get("source") != source:
        return False
    return True


def _cache_key(name: str, start: float | None, end: float | None,
               service: str | None, district: str | None, source: str | None) -> str:
    return f"{name}:{start}:{end}:{service}:{district}:{source}"

# Short TTL cache so the admin dashboard's frequent polling never re-runs the
# multi-table scans (keeps admin reads well under the latency budget). Writes
# (submit_feedback) invalidate it.
_CACHE: dict[str, tuple[float, Any]] = {}
_CACHE_TTL = 15.0


async def _cached(key: str, compute: Callable[[], Awaitable[dict]]) -> dict:
    now = time.time()
    hit = _CACHE.get(key)
    if hit and (now - hit[0]) < _CACHE_TTL:
        return hit[1]
    val = await compute()
    _CACHE[key] = (now, val)
    return val


def _invalidate() -> None:
    _CACHE.clear()


async def warm_cache() -> None:
    """Precompute the dashboard views once (e.g. after demo seeding) so the first
    admin load is already fast."""
    await bottlenecks()
    await feedback_insights()
    await service_quality()


async def log_event(
    event_type: str,
    service: str | None = None,
    district: str | None = None,
    meta: dict | None = None,
    *,
    user_id: str | None = None,
    session_id: str | None = None,
    request_id: str | None = None,
    source: str = "product",
    idempotency_key: str | None = None,
    occurred_at: float | None = None,
) -> dict:
    """Append one versioned analytics event and return the durable row."""
    if not _EVENT_TYPE_RE.fullmatch(event_type):
        raise ValueError(f"Invalid analytics event type: {event_type!r}")
    if not source or len(source) > 40:
        raise ValueError("Analytics event source must be 1-40 characters")
    if idempotency_key:
        existing = await get_store().list(
            EVENTS, where={"idempotency_key": idempotency_key}, limit=1
        )
        if existing:
            return existing[0]
    store = get_store()
    row = await store.insert(EVENTS, {
        "event_type": event_type,
        "schema_version": EVENT_SCHEMA_VERSION,
        "source": source,
        "user_id": user_id,
        "session_id": session_id,
        "request_id": request_id,
        "idempotency_key": idempotency_key,
        "service": service,
        "district": district,
        "meta": meta or {},
        "created_at": occurred_at if occurred_at is not None else now_ts(),
    })
    _invalidate()
    return row


async def submit_feedback(
    user_id: str | None,
    service: str | None,
    rating: int,
    comment: str = "",
    *,
    district: str | None = None,
    office: str | None = None,
    officer: str | None = None,
    issue_type: str = "general",
    session_id: str | None = None,
    interest_id: str | None = None,
) -> dict:
    store = get_store()
    row = await store.insert(FEEDBACK, {
        "user_id": user_id,
        "service": service,
        "district": district,
        "office": office,
        "officer": officer,
        "issue_type": issue_type,
        "rating": rating,
        "comment": comment,
        "session_id": session_id,
        "interest_id": interest_id,
        "created_at": now_ts(),
    })
    await log_event(
        "feedback",
        service=service,
        district=district,
        user_id=user_id,
        session_id=session_id,
        meta={"rating": rating, "issue_type": issue_type, "officer": officer},
        idempotency_key=f"feedback:{row['id']}",
    )
    # Negative / delay reports feed the community enrichment queue for admin review.
    if service and district and (rating <= 2 or issue_type in ("delay", "officer")):
        try:
            from src.services.checklist_service.enrichment import submit_report

            type_map = {
                "delay": "delay",
                "officer": "officer",
                "document": "document",
                "fee": "fee",
            }
            await submit_report(
                service=service,
                district=district,
                type_=type_map.get(issue_type, "other"),
                description=comment or f"Rating {rating}/5 — {issue_type}",
                office=office,
                reporter_user_id=user_id,
            )
        except Exception:
            pass
    return row


async def bottlenecks(*, start: float | None = None, end: float | None = None,
                     service: str | None = None, district: str | None = None,
                     source: str | None = None) -> dict:
    key = _cache_key("bottlenecks", start, end, service, district, source)
    return await _cached(key, lambda: _compute_bottlenecks(
        start=start, end=end, service=service, district=district, source=source
    ))


async def _compute_bottlenecks(*, start: float | None, end: float | None,
                               service: str | None, district: str | None,
                               source: str | None) -> dict:
    """Surface where citizens get stuck: most-requested services, abandoned
    journeys, and steps with the most reports/feedback."""
    store = get_store()
    events = await store.list(EVENTS)
    apps = await store.list("applications")
    enrichments = await store.list("enrichment_queue")

    events = [e for e in events if _in_window(
        e, start=start, end=end, service=service, district=district, source=source
    )]
    apps = [a for a in apps if _in_window(
        a, start=start, end=end, service=service, district=district
    )]
    enrichments = [e for e in enrichments if _in_window(
        e, start=start, end=end, service=service, district=district
    )]
    demand_events = [e for e in events if e.get("event_type") in DEMAND_EVENTS]
    service_demand = Counter(e["service"] for e in demand_events if e.get("service"))
    district_demand = Counter(e["district"] for e in demand_events if e.get("district"))
    source_counts = Counter(e.get("source") or "legacy" for e in events)

    # Stuck steps: applications not completed, grouped by current step label.
    stuck = Counter()
    for a in apps:
        if a.get("status") != "completed":
            steps = a.get("steps", [])
            idx = a.get("current_step", 0)
            if idx < len(steps):
                stuck[f"{a.get('service')}: {steps[idx]}"] += 1

    # Friction reported by community per service+district.
    friction = Counter(
        f"{e.get('service')} / {e.get('district')}" for e in enrichments
    )

    return {
        "top_services": service_demand.most_common(8),
        "top_districts": district_demand.most_common(8),
        "stuck_steps": stuck.most_common(8),
        "reported_friction": friction.most_common(8),
        "total_events": len(events),
        "demand_events": len(demand_events),
        "event_sources": dict(source_counts),
        "data_mode": "demo" if any(e.get("event_type") == "demo_seed_marker" for e in events) else "live",
        "event_schema_version": EVENT_SCHEMA_VERSION,
    }


async def feedback_insights(*, start: float | None = None, end: float | None = None,
                            service: str | None = None, district: str | None = None) -> dict:
    key = _cache_key("feedback", start, end, service, district, None)
    return await _cached(key, lambda: _compute_feedback_insights(
        start=start, end=end, service=service, district=district
    ))


async def _compute_feedback_insights(*, start: float | None, end: float | None,
                                     service: str | None, district: str | None) -> dict:
    store = get_store()
    rows = [r for r in await store.list(FEEDBACK) if _in_window(
        r, start=start, end=end, service=service, district=district
    )]
    if not rows:
        return {
            "count": 0,
            "avg_rating": None,
            "by_service": {},
            "by_issue_type": {},
            "recent_comments": [],
            "delay_reports": [],
            "officer_reports": [],
        }
    by_service: dict[str, list[int]] = defaultdict(list)
    by_issue: Counter = Counter()
    for r in rows:
        if r.get("service"):
            by_service[r["service"]].append(r.get("rating", 0))
        by_issue[r.get("issue_type", "general")] += 1
    avg_by_service = {s: round(sum(v) / len(v), 2) for s, v in by_service.items()}
    ratings = [r.get("rating", 0) for r in rows]
    comments = [r["comment"] for r in rows if r.get("comment")][-10:]

    delay_reports = [
        {
            "service": r.get("service"),
            "district": r.get("district"),
            "office": r.get("office"),
            "comment": r.get("comment"),
            "rating": r.get("rating"),
            "created_at": r.get("created_at"),
        }
        for r in rows
        if r.get("issue_type") == "delay" or (r.get("rating", 5) <= 2 and "delay" in (r.get("comment") or "").lower())
    ][-15:]

    officer_reports = [
        {
            "service": r.get("service"),
            "district": r.get("district"),
            "office": r.get("office"),
            "officer": r.get("officer"),
            "comment": r.get("comment"),
            "rating": r.get("rating"),
        }
        for r in rows
        if r.get("officer") or r.get("issue_type") == "officer"
    ][-15:]

    return {
        "count": len(rows),
        "avg_rating": round(sum(ratings) / len(ratings), 2),
        "by_service": avg_by_service,
        "by_issue_type": dict(by_issue.most_common()),
        "recent_comments": comments,
        "delay_reports": delay_reports,
        "officer_reports": officer_reports,
    }


async def service_quality(*, start: float | None = None, end: float | None = None,
                          service: str | None = None, district: str | None = None) -> dict:
    """Admin view: service demand, delays, officer friction, and scheduled follow-ups."""
    key = _cache_key("quality", start, end, service, district, None)
    return await _cached(key, lambda: _compute_service_quality(
        start=start, end=end, service=service, district=district
    ))


async def _compute_service_quality(*, start: float | None, end: float | None,
                                   service: str | None, district: str | None) -> dict:
    store = get_store()
    interests = [i for i in await store.list("service_interests") if _in_window(
        i, start=start, end=end, service=service, district=district
    )]
    events = [e for e in await store.list(EVENTS) if _in_window(
        e, start=start, end=end, service=service, district=district
    )]
    reminders = [r for r in await store.list("service_reminders") if _in_window(
        r, start=start, end=end, service=service, district=district
    )]
    feedback_rows = [r for r in await store.list(FEEDBACK) if _in_window(
        r, start=start, end=end, service=service, district=district
    )]
    enrichments = [e for e in await store.list("enrichment_queue") if _in_window(
        e, start=start, end=end, service=service, district=district
    )]

    demand_events = [e for e in events if e.get("event_type") in DEMAND_EVENTS]
    demand = Counter(e.get("service") for e in demand_events if e.get("service"))
    by_district = Counter(
        f"{e.get('service')} / {e.get('district')}"
        for e in demand_events
        if e.get("service") and e.get("district")
    )

    delay_by_service: Counter = Counter()
    delay_by_office: Counter = Counter()
    officer_mentions: Counter = Counter()
    for r in feedback_rows:
        svc = r.get("service")
        if not svc:
            continue
        if r.get("issue_type") == "delay" or r.get("rating", 5) <= 2:
            delay_by_service[svc] += 1
            if r.get("office"):
                delay_by_office[f"{svc} · {r['office']}"] += 1
        if r.get("officer"):
            officer_mentions[f"{svc} · {r['officer']} ({r.get('district', '?')})"] += 1

    pending_reminders = sum(1 for r in reminders if not r.get("sent"))
    active_interests = sum(1 for i in interests if i.get("status") == "active")

    enrichment_delays = [
        {
            "service": e.get("service"),
            "district": e.get("district"),
            "office": e.get("office"),
            "description": e.get("description"),
            "confirm_count": e.get("confirm_count", 1),
            "type": e.get("type"),
        }
        for e in enrichments
        if e.get("status") == "community-reported"
        and e.get("type") in ("delay", "officer", "other")
    ][:20]

    positive = [r for r in feedback_rows if r.get("rating", 0) >= 4 and r.get("issue_type") == "positive"]

    return {
        "demand_by_service": demand.most_common(10),
        "demand_by_district": by_district.most_common(10),
        "demand_event_count": len(demand_events),
        "demand_source": EVENTS,
        "delay_by_service": delay_by_service.most_common(10),
        "delay_by_office": delay_by_office.most_common(10),
        "officer_mentions": officer_mentions.most_common(10),
        "active_interests": active_interests,
        "pending_reminders": pending_reminders,
        "community_delay_reports": enrichment_delays,
        "positive_feedback_count": len(positive),
    }


async def timing_intelligence(*, service: str | None = None,
                              district: str | None = None) -> dict:
    """Where the seeded estimate and reality disagree.

    This is the institutional payoff of the visit-report loop: it names the
    offices that are genuinely slower than expected, which nobody currently
    measures. Every row states its provenance, because a service with no
    citizen reports is still only showing a synthetic prior.
    """
    from src.services.timing_service.catalog import (
        SOURCE_OBSERVED,
        SOURCE_PRIOR,
        TABLE,
        catalog_meta,
    )
    from src.services.timing_service.estimator import OBSERVATIONS

    store = get_store()
    operations = await store.list(TABLE)
    observations = await store.list(OBSERVATIONS)
    if service:
        operations = [r for r in operations if r.get("service") == service]
        observations = [r for r in observations if r.get("service") == service]
    if district:
        operations = [r for r in operations if (r.get("district") or "") == district]
        observations = [r for r in observations if (r.get("district") or "") == district]

    promote_at = int(catalog_meta()["promote_after_observations"])

    rows = []
    for row in operations:
        prior = row.get("prior_office_minutes")
        current = row.get("avg_office_minutes")
        sample = int(row.get("sample_size") or 0)
        gap_ratio = None
        if prior and current:
            gap_ratio = round(float(current) / float(prior), 2)
        rows.append({
            "service": row.get("service"),
            "district": row.get("district"),
            "prior_minutes": prior,
            "current_estimate_minutes": current,
            "gap_ratio": gap_ratio,
            "sample_size": sample,
            "source": row.get("source") or SOURCE_PRIOR,
            "confidence": row.get("confidence") or "low",
        })

    # Biggest disagreements first, but only where there is enough evidence to
    # justify pointing at an office.
    evidenced = [r for r in rows if r["gap_ratio"] and r["sample_size"] >= promote_at]
    evidenced.sort(key=lambda r: abs(r["gap_ratio"] - 1.0), reverse=True)

    turned_away = Counter()
    for observation in observations:
        if observation.get("outcome") == "turned_away":
            key = f"{observation.get('service')} / {observation.get('district') or 'any'}"
            turned_away[key] += 1

    weekday_keys = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
    weekday_totals: dict[str, list[float]] = {k: [] for k in weekday_keys}
    for observation in observations:
        weekday = observation.get("weekday")
        wait = observation.get("wait_minutes")
        if weekday is None or wait is None:
            continue
        if 0 <= int(weekday) <= 6:
            weekday_totals[weekday_keys[int(weekday)]].append(float(wait))

    observed_rows = [r for r in rows if r["source"] == SOURCE_OBSERVED]
    return {
        "services": rows,
        "biggest_gaps": evidenced[:10],
        "observed_weekday_minutes": {
            k: round(sum(v) / len(v), 1) for k, v in weekday_totals.items() if v
        },
        "turned_away": turned_away.most_common(10),
        "total_observations": len(observations),
        "services_with_observed_data": len(observed_rows),
        "services_still_on_prior": len(rows) - len(observed_rows),
        "promote_after_observations": promote_at,
        # Explicit so the dashboard can never imply these are measured figures.
        "disclaimer": (
            "Rows sourced 'synthetic_prior' are seeded planning estimates, not "
            "measured data. Only 'community_observed' rows reflect citizen reports."
        ),
    }


async def recompute() -> dict:
    return {
        "bottlenecks": await bottlenecks(),
        "feedback": await feedback_insights(),
        "service_quality": await service_quality(),
    }
