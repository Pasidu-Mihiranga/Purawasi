"""Turn citizen visit reports into a better estimate than the seeded prior.

This module is what makes the synthetic data defensible. The prior is a
starting guess; every citizen who reports an actual visit moves the estimate
toward reality, and once enough reports exist the row stops calling itself an
estimate and starts calling itself observed.

The blend is deliberately a simple shrinkage estimator rather than anything
fancier:

    posterior = (prior_weight * prior + n * observed_mean) / (prior_weight + n)

With ``prior_weight = 10`` a single outlier report barely moves the number,
while twenty consistent reports almost entirely replace it. That behaviour is
easy to explain to a citizen and easy to assert in a test, which matters more
here than statistical sophistication.
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass

from src.infrastructure.db.store import get_store, now_ts
from src.infrastructure.log import get_logger
from src.services.timing_service.catalog import (
    SOURCE_OBSERVED,
    SOURCE_OFFICIAL,
    SOURCE_PRIOR,
    TABLE,
    catalog_meta,
)

log = get_logger(__name__)

OBSERVATIONS = "service_wait_observations"

VALID_OUTCOMES = {"completed", "partial", "turned_away"}

# Defensive bounds. A mistyped "600 minutes" would otherwise poison the estimate
# for an entire district.
MIN_WAIT_MINUTES = 1
MAX_WAIT_MINUTES = 8 * 60


@dataclass
class Posterior:
    avg_office_minutes: float
    sample_size: int
    source: str
    confidence: str


def blend(prior: float, observations: list[float], *, prior_weight: int) -> float:
    """Shrinkage blend of a prior with observed values."""
    if not observations:
        return prior
    observed_mean = statistics.fmean(observations)
    n = len(observations)
    return (prior_weight * prior + n * observed_mean) / (prior_weight + n)


def confidence_for(sample_size: int, promote_at: int) -> str:
    if sample_size >= promote_at * 4:
        return "high"
    if sample_size >= promote_at:
        return "medium"
    return "low"


async def record_observation(
    user_id: str | None,
    service: str,
    *,
    wait_minutes: int,
    district: str | None = None,
    office: str | None = None,
    visited_on: str | None = None,
    weekday: int | None = None,
    arrival_time: str | None = None,
    trips: int | None = None,
    outcome: str = "completed",
    session_id: str | None = None,
    reminder_id: str | None = None,
) -> dict:
    """Append one citizen visit report and refresh the affected estimate."""
    if outcome not in VALID_OUTCOMES:
        raise ValueError(f"Unsupported visit outcome: {outcome}")
    if not (MIN_WAIT_MINUTES <= wait_minutes <= MAX_WAIT_MINUTES):
        raise ValueError(
            f"wait_minutes must be between {MIN_WAIT_MINUTES} and {MAX_WAIT_MINUTES}"
        )

    store = get_store()
    row = await store.insert(OBSERVATIONS, {
        "user_id": user_id,
        "service": service,
        "district": district,
        "office": office,
        "visited_on": visited_on,
        "weekday": weekday,
        "arrival_time": arrival_time,
        "wait_minutes": int(wait_minutes),
        "trips": trips,
        "outcome": outcome,
        "source": "citizen_report",
        "session_id": session_id,
        "reminder_id": reminder_id,
        "created_at": now_ts(),
    })

    try:
        await recompute(service, district)
    except Exception as exc:  # pragma: no cover - the report itself still counts
        log.warning(f"posterior recompute failed for {service}/{district}: {exc}")

    try:
        from src.services.analytics_service.aggregator import log_event

        await log_event(
            "visit_observed", service=service, district=district, user_id=user_id,
            session_id=session_id,
            meta={"wait_minutes": wait_minutes, "outcome": outcome, "trips": trips},
            idempotency_key=f"visit-observed:{row['id']}",
        )
    except Exception:  # pragma: no cover - telemetry must not block the report
        pass
    return row


async def observations_for(service: str, district: str | None = None) -> list[dict]:
    store = get_store()
    rows = await store.list(OBSERVATIONS, where={"service": service})
    if district:
        rows = [r for r in rows if (r.get("district") or "") == district]
    return rows


async def recompute(service: str, district: str | None = None) -> Posterior | None:
    """Fold observations into the stored estimate for a service/district.

    Never touches a row marked ``official``: published department data outranks
    anything inferred from citizen reports.
    """
    store = get_store()
    meta = catalog_meta()
    prior_weight = int(meta["prior_weight"])
    promote_at = int(meta["promote_after_observations"])

    rows = await store.list(TABLE, where={"service": service})
    target = None
    if district:
        target = next(
            (r for r in rows if (r.get("district") or "").lower() == district.lower()), None
        )
    if target is None:
        target = next((r for r in rows if not r.get("district")), None)
    if target is None:
        return None
    if target.get("source") == SOURCE_OFFICIAL:
        return None

    observations = await observations_for(service, district)
    # Only completed/partial visits describe a wait. Being turned away is a
    # different signal and would understate the real queue.
    waits = [
        float(o["wait_minutes"]) for o in observations
        if o.get("wait_minutes") and o.get("outcome") in {"completed", "partial"}
    ]
    if not waits:
        return None

    prior_value = float(target.get("avg_office_minutes") or statistics.fmean(waits))
    # Blend against the *original* prior, not the last posterior, so repeated
    # recomputes converge instead of drifting.
    baseline = float(target.get("prior_office_minutes") or prior_value)
    posterior_value = blend(baseline, waits, prior_weight=prior_weight)
    sample_size = len(waits)
    source = SOURCE_OBSERVED if sample_size >= promote_at else target.get("source") or SOURCE_PRIOR

    patch = {
        "avg_office_minutes": round(posterior_value, 1),
        "sample_size": sample_size,
        "source": source,
        "confidence": confidence_for(sample_size, promote_at),
        "updated_at": now_ts(),
    }
    # Remember the untouched prior once, so the blend stays anchored.
    if target.get("prior_office_minutes") is None:
        patch["prior_office_minutes"] = baseline
    await store.update(TABLE, target["id"], patch)

    return Posterior(
        avg_office_minutes=patch["avg_office_minutes"],
        sample_size=sample_size,
        source=source,
        confidence=patch["confidence"],
    )


async def observed_weekday_load(service: str, district: str | None = None) -> dict[str, float]:
    """Mean reported wait per weekday, for the admin heatmap."""
    keys = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
    buckets: dict[str, list[float]] = {k: [] for k in keys}
    for observation in await observations_for(service, district):
        weekday = observation.get("weekday")
        wait = observation.get("wait_minutes")
        if weekday is None or wait is None:
            continue
        if 0 <= int(weekday) <= 6:
            buckets[keys[int(weekday)]].append(float(wait))
    return {k: round(statistics.fmean(v), 1) for k, v in buckets.items() if v}
