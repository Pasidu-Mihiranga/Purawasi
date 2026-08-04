"""Sri Lankan working calendar — closures and load patterns.

A visit plan that ignores Poya days is actively harmful in Sri Lanka, so holiday
awareness is part of the timing core rather than a nice-to-have.

Honesty rule: while ``config/sl_calendar.yaml`` is marked ``verified: false``,
every holiday finding is returned with ``verified=False`` and callers must
present it as "possible closure — confirm with the official holiday list"
rather than as a fact.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
CALENDAR_YAML = ROOT / "config" / "sl_calendar.yaml"

# Government counters follow the `public` holiday list.
GOVERNMENT_HOLIDAY_TYPE = "public"


@dataclass
class Holiday:
    day: date
    name: str
    types: list[str] = field(default_factory=list)
    verified: bool = False

    def closes_government_offices(self) -> bool:
        return GOVERNMENT_HOLIDAY_TYPE in self.types


@lru_cache
def _raw() -> dict:
    return yaml.safe_load(CALENDAR_YAML.read_text(encoding="utf-8")) or {}


def calendar_meta() -> dict:
    meta = dict(_raw().get("meta") or {})
    meta.setdefault("verified", False)
    meta.setdefault("weekend_days", [5, 6])
    return meta


def is_verified() -> bool:
    return bool(calendar_meta().get("verified"))


def weekend_days() -> set[int]:
    return {int(d) for d in calendar_meta().get("weekend_days", [5, 6])}


def office_hours_defaults() -> dict:
    return dict(_raw().get("office_hours") or {})


def load_patterns() -> dict:
    patterns = dict(_raw().get("load_patterns") or {})
    patterns.setdefault("month_start_working_days", 5)
    patterns.setdefault("month_end_working_days", 3)
    patterns.setdefault("post_holiday_days", 1)
    return patterns


@lru_cache
def _holiday_index() -> dict[date, list[Holiday]]:
    verified = is_verified()
    index: dict[date, list[Holiday]] = {}
    for entry in _raw().get("holidays") or []:
        raw_day = entry.get("date")
        if raw_day is None:
            continue
        day = raw_day if isinstance(raw_day, date) else datetime.strptime(str(raw_day), "%Y-%m-%d").date()
        holiday = Holiday(
            day=day,
            name=entry.get("name", "Public holiday"),
            types=list(entry.get("types") or []),
            verified=verified,
        )
        index.setdefault(day, []).append(holiday)
    return index


def holidays_on(day: date) -> list[Holiday]:
    return list(_holiday_index().get(day, []))


def is_weekend(day: date) -> bool:
    return day.weekday() in weekend_days()


def is_government_closed(day: date) -> bool:
    """True when government counters are closed (weekend or a public holiday)."""
    if is_weekend(day):
        return True
    return any(h.closes_government_offices() for h in holidays_on(day))


def closure_reason(day: date) -> str | None:
    if is_weekend(day):
        return "weekend"
    names = [h.name for h in holidays_on(day) if h.closes_government_offices()]
    return names[0] if names else None


def next_working_day(day: date, *, inclusive: bool = True) -> date:
    """First day on or after ``day`` when government offices are open."""
    candidate = day if inclusive else day + timedelta(days=1)
    # A full year is far more than enough; the bound just prevents a runaway loop
    # if the calendar were ever misconfigured to close every day.
    for _ in range(370):
        if not is_government_closed(candidate):
            return candidate
        candidate += timedelta(days=1)
    return candidate


def add_working_days(start: date, days: int) -> date:
    """Advance ``days`` government working days from ``start`` (exclusive)."""
    if days <= 0:
        return next_working_day(start)
    current = start
    remaining = days
    while remaining > 0:
        current += timedelta(days=1)
        if not is_government_closed(current):
            remaining -= 1
    return current


def working_days_between(start: date, end: date) -> int:
    """Count of working days strictly after ``start`` up to and including ``end``."""
    if end <= start:
        return 0
    count = 0
    current = start
    while current < end:
        current += timedelta(days=1)
        if not is_government_closed(current):
            count += 1
    return count


def working_day_ordinal(day: date) -> int:
    """1-based position of ``day`` among the working days of its month."""
    first = day.replace(day=1)
    ordinal = 0
    current = first
    while current <= day:
        if not is_government_closed(current):
            ordinal += 1
        current += timedelta(days=1)
    return ordinal


def working_days_in_month(day: date) -> int:
    first = day.replace(day=1)
    next_month = (first + timedelta(days=32)).replace(day=1)
    count = 0
    current = first
    while current < next_month:
        if not is_government_closed(current):
            count += 1
        current += timedelta(days=1)
    return count


def is_post_holiday(day: date) -> bool:
    """True when ``day`` is the first working day after a closure — backlog day."""
    if is_government_closed(day):
        return False
    previous = day - timedelta(days=1)
    return is_government_closed(previous)


def load_factor(day: date, seasonality: dict | None = None) -> tuple[float, list[str]]:
    """Seasonal crowd multiplier for a date, plus human-readable reasons."""
    seasonality = seasonality or {}
    patterns = load_patterns()
    factor = 1.0
    reasons: list[str] = []

    if is_post_holiday(day):
        surge = float(seasonality.get("post_holiday_surge", 1.0))
        if surge > 1.0:
            factor *= surge
            reasons.append("first working day after a closure — backlog is heaviest")

    ordinal = working_day_ordinal(day)
    total = working_days_in_month(day)
    if ordinal <= int(patterns["month_start_working_days"]):
        surge = float(seasonality.get("month_start_surge", 1.0))
        if surge > 1.0:
            factor *= surge
            reasons.append("start of the month is busier")
    elif total - ordinal < int(patterns["month_end_working_days"]):
        surge = float(seasonality.get("month_end_surge", 1.0))
        if surge > 1.0:
            factor *= surge
            reasons.append("end of the month is busier")

    peak_months = seasonality.get("peak_months") or []
    if day.month in peak_months:
        factor *= 1.2
        reasons.append("this is a peak month for the service")

    return round(factor, 3), reasons
