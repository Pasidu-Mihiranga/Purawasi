"""Process Analytics + Feedback Intelligence (plan §5, §8.2, §14).

Aggregates ``analytics_events`` and ``feedback`` into bottleneck and sentiment
views for the institution dashboard. Runs inline or as an Arq job.
"""

from __future__ import annotations

import time
from collections import Counter, defaultdict
from collections.abc import Awaitable, Callable
from typing import Any

from src.infrastructure.db.store import get_store, now_ts

EVENTS = "analytics_events"
FEEDBACK = "feedback"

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


async def log_event(event_type: str, service: str | None = None,
                    district: str | None = None, meta: dict | None = None) -> None:
    store = get_store()
    await store.insert(EVENTS, {
        "event_type": event_type, "service": service, "district": district,
        "meta": meta or {}, "created_at": now_ts(),
    })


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
        meta={"rating": rating, "issue_type": issue_type, "officer": officer},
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


async def bottlenecks() -> dict:
    return await _cached("bottlenecks", _compute_bottlenecks)


async def _compute_bottlenecks() -> dict:
    """Surface where citizens get stuck: most-requested services, abandoned
    journeys, and steps with the most reports/feedback."""
    store = get_store()
    events = await store.list(EVENTS)
    apps = await store.list("applications")
    enrichments = await store.list("enrichment_queue")

    service_demand = Counter(e["service"] for e in events if e.get("service"))
    district_demand = Counter(e["district"] for e in events if e.get("district"))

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
    }


async def feedback_insights() -> dict:
    store = get_store()
    rows = await store.list(FEEDBACK)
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


async def service_quality() -> dict:
    """Admin view: service demand, delays, officer friction, and scheduled follow-ups."""
    store = get_store()
    interests = await store.list("service_interests")
    reminders = await store.list("service_reminders")
    feedback_rows = await store.list(FEEDBACK)
    enrichments = await store.list("enrichment_queue")

    demand = Counter(i.get("service") for i in interests if i.get("service"))
    by_district = Counter(
        f"{i.get('service')} / {i.get('district')}" for i in interests if i.get("service")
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
        "delay_by_service": delay_by_service.most_common(10),
        "delay_by_office": delay_by_office.most_common(10),
        "officer_mentions": officer_mentions.most_common(10),
        "active_interests": active_interests,
        "pending_reminders": pending_reminders,
        "community_delay_reports": enrichment_delays,
        "positive_feedback_count": len(positive),
    }


async def recompute() -> dict:
    return {
        "bottlenecks": await bottlenecks(),
        "feedback": await feedback_insights(),
        "service_quality": await service_quality(),
    }
