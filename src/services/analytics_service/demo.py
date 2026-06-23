"""Demo-data seeding for the institution analytics dashboards.

Populates ``analytics_events``, ``feedback``, ``service_interests``,
``service_reminders``, ``applications`` and ``enrichment_queue`` with realistic
Sri Lankan government-service data so the admin Bottleneck, Feedback, and
Service-Quality boards render richly during a demonstration.

Re-runnable: rows are tagged ``demo=True`` and cleared before re-seeding (only
on stores that support delete; otherwise it appends).
"""

from __future__ import annotations

import random
import uuid

from src.infrastructure.db.store import get_store, now_ts
from src.infrastructure.log import get_logger

log = get_logger(__name__)

SERVICES = [
    "passport", "nic", "birth_certificate", "vehicle_registration",
    "business_registration", "welfare", "land_deed", "marriage_certificate",
]
DISTRICTS = [
    "Colombo", "Gampaha", "Kandy", "Galle", "Kurunegala",
    "Jaffna", "Anuradhapura", "Batticaloa", "Matara", "Ratnapura",
]
OFFICES = {
    "passport": "Department of Immigration & Emigration",
    "nic": "Department for Registration of Persons",
    "birth_certificate": "Divisional Secretariat",
    "vehicle_registration": "Department of Motor Traffic",
    "business_registration": "Registrar of Companies",
    "welfare": "Divisional Secretariat (Samurdhi)",
    "land_deed": "Land Registry",
    "marriage_certificate": "Divisional Secretariat",
}
OFFICERS = ["A. Perera", "S. Fernando", "K. Rajapaksha", "M. Nizam", "T. Sivakumar"]
DELAY_COMMENTS = [
    "Document verification took 14 days — far longer than told.",
    "Had to visit three times; missing form each time.",
    "Counter closed early, wasted a full day of travel.",
    "Fee was higher at the office than listed online.",
    "Officer asked for an extra document not on the checklist.",
]
POSITIVE_COMMENTS = [
    "Very smooth, the checklist matched exactly.",
    "Staff were helpful and the process was quick.",
    "Online appointment saved me a lot of time.",
]
ISSUE_TYPES = ["general", "delay", "officer", "document", "fee", "positive"]


_MARKER = "demo_seed_marker"


async def _already_seeded(store) -> bool:
    try:
        rows = await store.list("analytics_events", where={"event_type": _MARKER}, limit=1)
        return bool(rows)
    except Exception:
        return False


async def seed_demo_analytics(days: int = 21, force: bool = False) -> dict[str, int]:
    """Insert demo analytics rows. Idempotent: a sentinel marker row prevents
    duplicate accumulation across restarts (override with force=True).

    Note: rows carry no synthetic ``demo`` column — that would fail strict
    Postgres schemas and silently divert inserts to the memory fallback. Returns
    counts inserted per table.
    """
    store = get_store()
    if not force and await _already_seeded(store):
        return {"skipped": True}

    rng = random.Random(7)
    day = 86400
    now = now_ts()
    counts = {"analytics_events": 0, "feedback": 0, "service_interests": 0,
              "service_reminders": 0, "applications": 0, "enrichment_queue": 0}

    # Sentinel so subsequent startups don't re-seed.
    try:
        await store.insert("analytics_events", {
            "event_type": _MARKER, "service": None, "district": None,
            "meta": {}, "created_at": now,
        })
    except Exception:
        pass

    async def ins(table: str, row: dict) -> None:
        try:
            await store.insert(table, row)
            counts[table] += 1
        except Exception as exc:  # pragma: no cover
            log.debug(f"demo insert {table} skipped: {exc}")

    # Demand: service_interests + analytics events (passport/nic skewed high).
    weights = [9, 8, 5, 6, 4, 5, 3, 3]
    for _ in range(160):
        svc = rng.choices(SERVICES, weights=weights)[0]
        dist = rng.choice(DISTRICTS)
        ts = now - rng.uniform(0, days * day)
        await ins("service_interests", {
            "id": str(uuid.uuid4()), "user_id": f"guest-{rng.randint(1000, 9999)}",
            "service": svc, "district": dist, "office": OFFICES[svc],
            "status": rng.choice(["active", "active", "active", "completed"]),
            "created_at": ts,
        })
        await ins("analytics_events", {
            "event_type": "service_query", "service": svc, "district": dist,
            "meta": {}, "created_at": ts,
        })

    # Applications in progress → stuck-step analytics.
    step_sets = {
        "passport": ["Gather documents", "Pay fee", "Submit at office", "Biometrics", "Collect"],
        "nic": ["Get GN certificate", "Fill form", "Submit at DS", "Verification", "Issue"],
        "vehicle_registration": ["Inspection", "Pay revenue", "Submit forms", "Approval"],
        "welfare": ["Eligibility check", "GN verification", "DS approval", "Disbursement"],
    }
    for _ in range(50):
        svc = rng.choice(list(step_sets))
        steps = step_sets[svc]
        completed = rng.random() < 0.25
        await ins("applications", {
            "id": str(uuid.uuid4()), "user_id": f"guest-{rng.randint(1000, 9999)}",
            "service": svc, "district": rng.choice(DISTRICTS), "steps": steps,
            "current_step": len(steps) - 1 if completed else rng.randint(0, len(steps) - 2),
            "status": "completed" if completed else "in_progress",
            "created_at": now - rng.uniform(0, days * day),
        })

    # Feedback: mix of delays/officer/positive → feedback + quality boards.
    for _ in range(90):
        svc = rng.choices(SERVICES, weights=weights)[0]
        dist = rng.choice(DISTRICTS)
        issue = rng.choices(ISSUE_TYPES, weights=[5, 6, 3, 3, 2, 6])[0]
        if issue == "positive":
            rating, comment = rng.choice([4, 5]), rng.choice(POSITIVE_COMMENTS)
        elif issue in ("delay", "officer", "document", "fee"):
            rating, comment = rng.choice([1, 2, 2, 3]), rng.choice(DELAY_COMMENTS)
        else:
            rating, comment = rng.choice([3, 4]), ""
        await ins("feedback", {
            "id": str(uuid.uuid4()), "user_id": f"guest-{rng.randint(1000, 9999)}",
            "service": svc, "district": dist, "office": OFFICES[svc],
            "officer": rng.choice(OFFICERS) if issue == "officer" else None,
            "issue_type": issue, "rating": rating, "comment": comment,
            "created_at": now - rng.uniform(0, days * day),
        })

    # Community-reported friction → enrichment queue (admin review + bottlenecks).
    for _ in range(24):
        svc = rng.choice(SERVICES)
        dist = rng.choice(DISTRICTS)
        typ = rng.choice(["delay", "document", "fee", "officer", "other"])
        await ins("enrichment_queue", {
            "id": str(uuid.uuid4()), "service": svc, "district": dist,
            "office": OFFICES[svc], "type": typ,
            "description": rng.choice(DELAY_COMMENTS),
            "reporter_user_id": f"guest-{rng.randint(1000, 9999)}",
            "status": "community-reported", "confirm_count": rng.randint(1, 5),
            "created_at": now - rng.uniform(0, days * day),
        })

    # Pending follow-up reminders.
    for _ in range(12):
        svc = rng.choice(SERVICES)
        await ins("service_reminders", {
            "id": str(uuid.uuid4()), "user_id": f"guest-{rng.randint(1000, 9999)}",
            "service": svc, "district": rng.choice(DISTRICTS),
            "remind_at": now + rng.uniform(day, 7 * day), "sent": False,
            "created_at": now,
        })

    log.info(f"Demo analytics seeded: {counts}")
    return counts
