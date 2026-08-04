"""Load and seed the service operations catalog (config/service_operations.yaml).

The YAML is the *prior*. The ``service_operations`` table is the live estimate:
it starts as a copy of the prior and is updated in place as citizen observations
arrive. Seeding is idempotent so restarts never duplicate or clobber rows that
already carry real observations.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from src.infrastructure.db.store import get_store, now_ts
from src.infrastructure.log import get_logger

log = get_logger(__name__)

ROOT = Path(__file__).resolve().parents[3]
OPERATIONS_YAML = ROOT / "config" / "service_operations.yaml"

TABLE = "service_operations"

SOURCE_PRIOR = "synthetic_prior"
SOURCE_OBSERVED = "community_observed"
SOURCE_OFFICIAL = "official"

# Sources ordered by how much they may be trusted. A seeded prior must never
# overwrite an estimate that has been upgraded by real reports.
_SOURCE_RANK = {SOURCE_PRIOR: 0, SOURCE_OBSERVED: 1, SOURCE_OFFICIAL: 2}


@lru_cache
def _raw() -> dict:
    return yaml.safe_load(OPERATIONS_YAML.read_text(encoding="utf-8")) or {}


def catalog_meta() -> dict:
    meta = dict(_raw().get("meta") or {})
    meta.setdefault("provenance", SOURCE_PRIOR)
    meta.setdefault("promote_after_observations", 5)
    meta.setdefault("prior_weight", 10)
    return meta


def defaults() -> dict:
    return dict(_raw().get("defaults") or {})


def district_multiplier(district: str | None) -> float:
    if not district:
        return 1.0
    table = _raw().get("district_multipliers") or {}
    return float(table.get(district, 1.0))


def known_services() -> list[str]:
    return sorted((_raw().get("services") or {}).keys())


def _merge(base: dict, override: dict) -> dict:
    """Shallow-merge one level deep so a service can override a single subkey."""
    out = {**base}
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = {**out[key], **value}
        else:
            out[key] = value
    return out


def service_prior(service: str) -> dict:
    """Resolved prior for a service: defaults merged with its explicit entry."""
    entry = (_raw().get("services") or {}).get(service) or {}
    return _merge(defaults(), entry)


def _row_from_prior(service: str, prior: dict, district: str | None = None) -> dict:
    """Flatten a nested prior into a ``service_operations`` row."""
    on_site = prior.get("on_site") or {}
    processing = prior.get("processing") or {}
    normal = processing.get("normal_days") or [None, None]
    multiplier = district_multiplier(district)

    def _scaled(value: Any) -> float | None:
        if value is None:
            return None
        return round(float(value) * multiplier, 1)

    return {
        "service": service,
        "district": district,
        "office": None,
        "avg_office_minutes": _scaled(on_site.get("avg_minutes")),
        "p90_office_minutes": _scaled(on_site.get("p90_minutes")),
        "processing_days_min": normal[0],
        "processing_days_max": normal[1] if len(normal) > 1 else normal[0],
        "typical_trips": processing.get("typical_trips", 1),
        "counter_open": on_site.get("counter_open"),
        "counter_close": on_site.get("counter_close"),
        "token_cutoff": on_site.get("token_cutoff"),
        "best_arrival": on_site.get("best_arrival"),
        "crowd_by_weekday": prior.get("crowd_index") or {},
        "seasonality": prior.get("seasonality") or {},
        "online_alternative": prior.get("online_alternative") or {},
        "department": prior.get("department"),
        "source": SOURCE_PRIOR,
        "sample_size": 0,
        "confidence": prior.get("confidence", "low"),
        "updated_at": now_ts(),
    }


async def seed_service_operations(force: bool = False) -> int:
    """Insert the synthetic prior for every catalogued service.

    Idempotent. An existing row is left untouched unless ``force`` is set, and
    even then a row whose source outranks the prior (real observations or
    official data) is never downgraded back to a seeded estimate.
    """
    store = get_store()
    services = (_raw().get("services") or {})
    written = 0
    for service in services:
        existing = await store.list(TABLE, where={"service": service}, limit=1)
        existing_national = [row for row in existing if not row.get("district")]
        if existing_national:
            row = existing_national[0]
            if not force:
                continue
            if _SOURCE_RANK.get(row.get("source"), 0) > _SOURCE_RANK[SOURCE_PRIOR]:
                log.debug(f"Keeping observed operations row for {service}")
                continue
            await store.update(TABLE, row["id"], _row_from_prior(service, service_prior(service)))
            written += 1
            continue
        await store.insert(TABLE, _row_from_prior(service, service_prior(service)))
        written += 1
    if written:
        log.info(f"Seeded {written} service operations row(s) from the synthetic prior")
    return written


async def get_operations(service: str, district: str | None = None) -> dict | None:
    """Best available operations row for a service, preferring a district match.

    Falls back to the national row, then to an in-memory projection of the YAML
    prior so the advisor still works before the store has been seeded.
    """
    store = get_store()
    rows = await store.list(TABLE, where={"service": service})
    if district:
        scoped = [r for r in rows if (r.get("district") or "").lower() == district.lower()]
        if scoped:
            return _with_district_scaling(scoped[0], district, already_scaled=True)
    national = [r for r in rows if not r.get("district")]
    if national:
        return _with_district_scaling(national[0], district)
    if service in (_raw().get("services") or {}):
        return _row_from_prior(service, service_prior(service), district)
    return None


def _with_district_scaling(row: dict, district: str | None,
                           *, already_scaled: bool = False) -> dict:
    """Apply the district load multiplier to a national row."""
    if already_scaled or not district:
        return dict(row)
    multiplier = district_multiplier(district)
    if multiplier == 1.0:
        return dict(row)
    out = dict(row)
    out["district"] = district
    for field in ("avg_office_minutes", "p90_office_minutes"):
        if out.get(field) is not None:
            out[field] = round(float(out[field]) * multiplier, 1)
    return out
