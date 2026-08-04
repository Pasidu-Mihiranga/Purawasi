"""Visit advisor — turns operations data into a concrete "when to go" plan.

The output is deliberately shaped as guidance, not fact. Every ``VisitPlan``
carries its ``provenance`` and a localized disclaimer, and the renderers are
required to show them. A citizen acting on a wrong closure or cut-off wastes a
day of travel, so unverified calendar data is always marked unconfirmed.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date, timedelta

from src.services.timing_service import calendar as work_calendar
from src.services.timing_service.catalog import (
    SOURCE_OBSERVED,
    SOURCE_OFFICIAL,
    SOURCE_PRIOR,
    catalog_meta,
    get_operations,
)

_WEEKDAY_KEYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
_WEEKDAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday",
                  "Friday", "Saturday", "Sunday"]

# How far ahead to look for recommended days.
_HORIZON_DAYS = 21

DISCLAIMERS = {
    "en": ("Timing is a planning estimate, not an official commitment. "
           "Confirm opening hours with the office before you travel."),
    "si": ("මෙම කාල දත්ත සැලසුම් කිරීම සඳහා පමණක් වන ඇස්තමේන්තුවකි; නිල පොරොන්දුවක් නොවේ. "
           "යාමට පෙර කාර්යාලයේ විවෘත වේලාවන් තහවුරු කරගන්න."),
    "ta": ("இந்த நேரத் தகவல் ஒரு திட்டமிடல் மதிப்பீடு மட்டுமே, அதிகாரப்பூர்வ உறுதிமொழி அல்ல. "
           "பயணிக்கும் முன் அலுவலக நேரத்தை உறுதிப்படுத்தவும்."),
}

UNVERIFIED_CALENDAR_NOTE = {
    "en": "Public holiday dates are not yet confirmed against the official gazette.",
    "si": "රජයේ නිවාඩු දින නිල ගැසට් පත්‍රයට එරෙහිව තවම තහවුරු කර නොමැත.",
    "ta": "பொது விடுமுறை தேதிகள் அதிகாரப்பூர்வ வர்த்தமானியுடன் இன்னும் உறுதிப்படுத்தப்படவில்லை.",
}


@dataclass
class DayAdvice:
    day: str              # ISO date
    weekday: str
    crowd_score: float    # relative, lower is quieter
    open: bool
    closure_reason: str | None = None
    notes: list[str] = field(default_factory=list)


@dataclass
class VisitPlan:
    service: str
    district: str | None
    available: bool
    provenance: str = SOURCE_PRIOR
    confidence: str = "low"
    sample_size: int = 0
    recommended_days: list[DayAdvice] = field(default_factory=list)
    busiest_weekdays: list[str] = field(default_factory=list)
    quietest_weekdays: list[str] = field(default_factory=list)
    arrive_by: str | None = None
    token_cutoff: str | None = None
    counter_open: str | None = None
    counter_close: str | None = None
    expected_on_site_minutes: tuple[int, int] | None = None
    expected_total_days: tuple[int, int] | None = None
    typical_trips: int = 1
    online_alternative: dict = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    disclaimer: str = ""
    calendar_verified: bool = True

    def to_dict(self) -> dict:
        data = asdict(self)
        data["recommended_days"] = [asdict(d) for d in self.recommended_days]
        if self.expected_on_site_minutes:
            data["expected_on_site_minutes"] = list(self.expected_on_site_minutes)
        if self.expected_total_days:
            data["expected_total_days"] = list(self.expected_total_days)
        return data


def _label(source: str, sample_size: int, language: str = "en") -> str:
    """Citizen-facing provenance label. Never says "official" for a prior."""
    if source == SOURCE_OFFICIAL:
        return {"en": "Official department data",
                "si": "නිල දෙපාර්තමේන්තු දත්ත",
                "ta": "அதிகாரப்பூர்வ திணைக்கள தரவு"}.get(language, "Official department data")
    if source == SOURCE_OBSERVED:
        return {"en": f"Based on {sample_size} citizen reports",
                "si": f"පුරවැසි වාර්තා {sample_size}ක් මත පදනම්ව",
                "ta": f"{sample_size} குடிமக்கள் அறிக்கைகளின் அடிப்படையில்"}.get(
                    language, f"Based on {sample_size} citizen reports")
    return {"en": "Planning estimate — not measured data",
            "si": "සැලසුම් ඇස්තමේන්තුවක් — මනින ලද දත්ත නොවේ",
            "ta": "திட்டமிடல் மதிப்பீடு — அளவிடப்பட்ட தரவு அல்ல"}.get(
                language, "Planning estimate — not measured data")


def provenance_label(plan: VisitPlan, language: str = "en") -> str:
    return _label(plan.provenance, plan.sample_size, language)


def _crowd_for(day: date, crowd: dict, seasonality: dict) -> tuple[float, list[str]]:
    base = float(crowd.get(_WEEKDAY_KEYS[day.weekday()], 60) or 0)
    factor, reasons = work_calendar.load_factor(day, seasonality)
    return round(base * factor, 1), reasons


def _rank_weekdays(crowd: dict) -> tuple[list[str], list[str]]:
    """Busiest and quietest open weekdays by base crowd index."""
    scored = [
        (_WEEKDAY_NAMES[i], float(crowd.get(key, 0) or 0))
        for i, key in enumerate(_WEEKDAY_KEYS)
        if float(crowd.get(key, 0) or 0) > 0
    ]
    if not scored:
        return [], []
    scored.sort(key=lambda kv: kv[1], reverse=True)
    busiest = [name for name, _ in scored[:2]]
    quietest = [name for name, _ in scored[-2:]][::-1]
    return busiest, quietest


def _minute_range(avg: float | None, p90: float | None) -> tuple[int, int] | None:
    if avg is None:
        return None
    low = int(round(avg * 0.7))
    high = int(round(p90)) if p90 else int(round(avg * 1.8))
    return (max(5, low), max(low + 5, high))


async def plan_visit(
    service: str,
    district: str | None = None,
    *,
    today: date | None = None,
    target: date | None = None,
    language: str = "en",
    horizon_days: int = _HORIZON_DAYS,
) -> VisitPlan:
    """Build a visit plan for a service, optionally around a target date."""
    ops = await get_operations(service, district)
    if not ops:
        return VisitPlan(service=service, district=district, available=False,
                         disclaimer=DISCLAIMERS.get(language, DISCLAIMERS["en"]))

    today = today or date.today()
    crowd = ops.get("crowd_by_weekday") or {}
    seasonality = ops.get("seasonality") or {}
    calendar_verified = work_calendar.is_verified()

    # Score each open day in the horizon; quieter is better.
    candidates: list[DayAdvice] = []
    for offset in range(0, max(1, horizon_days)):
        day = today + timedelta(days=offset)
        closed = work_calendar.is_government_closed(day)
        reason = work_calendar.closure_reason(day) if closed else None
        score, notes = _crowd_for(day, crowd, seasonality)
        if closed:
            score = float("inf")
        candidates.append(DayAdvice(
            day=day.isoformat(),
            weekday=_WEEKDAY_NAMES[day.weekday()],
            crowd_score=score if score != float("inf") else -1.0,
            open=not closed,
            closure_reason=reason,
            notes=notes,
        ))

    open_days = [c for c in candidates if c.open and c.crowd_score >= 0]
    # Skip today: advice to "go today, arrive at 7:45" is usually already stale.
    future_open = [c for c in open_days if c.day != today.isoformat()] or open_days
    recommended = sorted(future_open, key=lambda c: (c.crowd_score, c.day))[:3]

    busiest, quietest = _rank_weekdays(crowd)
    warnings: list[str] = []

    if not calendar_verified:
        warnings.append(UNVERIFIED_CALENDAR_NOTE.get(
            language, UNVERIFIED_CALENDAR_NOTE["en"]))

    # Closures inside the horizon are worth calling out explicitly.
    closures = [c for c in candidates if not c.open and c.closure_reason
                and c.closure_reason != "weekend"][:3]
    for closure in closures:
        prefix = "Likely closed" if not calendar_verified else "Closed"
        warnings.append(f"{prefix} on {closure.day} — {closure.closure_reason}.")

    if target is not None:
        if work_calendar.is_government_closed(target):
            reason = work_calendar.closure_reason(target) or "a closure"
            nxt = work_calendar.next_working_day(target, inclusive=False)
            warnings.append(
                f"You picked {target.isoformat()}, which falls on {reason}. "
                f"The next open day is {nxt.isoformat()}."
            )
        else:
            factor, reasons = work_calendar.load_factor(target, seasonality)
            for reason in reasons:
                warnings.append(f"{target.isoformat()}: {reason}.")

    cutoff = ops.get("token_cutoff")
    if cutoff:
        warnings.append(
            f"Counters usually stop issuing tokens around {cutoff}; "
            "arriving later often means returning another day."
        )

    online = ops.get("online_alternative") or {}
    if online.get("available") and online.get("saves_trips"):
        warnings.append(
            f"An online option may save about {online['saves_trips']} trip(s)."
        )

    source = ops.get("source") or SOURCE_PRIOR
    sample = int(ops.get("sample_size") or 0)
    promote_at = int(catalog_meta()["promote_after_observations"])
    if source == SOURCE_PRIOR and sample >= promote_at:
        source = SOURCE_OBSERVED

    return VisitPlan(
        service=service,
        district=district,
        available=True,
        provenance=source,
        confidence=ops.get("confidence") or "low",
        sample_size=sample,
        recommended_days=recommended,
        busiest_weekdays=busiest,
        quietest_weekdays=quietest,
        arrive_by=ops.get("best_arrival"),
        token_cutoff=cutoff,
        counter_open=ops.get("counter_open"),
        counter_close=ops.get("counter_close"),
        expected_on_site_minutes=_minute_range(
            ops.get("avg_office_minutes"), ops.get("p90_office_minutes")
        ),
        expected_total_days=(
            (int(ops["processing_days_min"]), int(ops["processing_days_max"]))
            if ops.get("processing_days_min") is not None
            and ops.get("processing_days_max") is not None
            else None
        ),
        typical_trips=int(ops.get("typical_trips") or 1),
        online_alternative=online,
        warnings=warnings,
        disclaimer=DISCLAIMERS.get(language, DISCLAIMERS["en"]),
        calendar_verified=calendar_verified,
    )


def render_text(plan: VisitPlan, language: str = "en") -> str:
    """Plain-text rendering for channels that cannot show rich blocks.

    Telegram and WhatsApp only send text, so without this the whole feature is
    silently missing for citizens who use the product through a messenger.
    """
    if not plan.available:
        return ""
    lines: list[str] = []
    heading = {"en": "Planning your visit",
               "si": "ඔබේ පැමිණීම සැලසුම් කිරීම",
               "ta": "உங்கள் வருகையைத் திட்டமிடுதல்"}.get(language, "Planning your visit")
    lines.append(f"{heading} ({provenance_label(plan, language)})")

    if plan.recommended_days:
        best = plan.recommended_days[0]
        lines.append(f"- Best day soon: {best.weekday} {best.day}")
    if plan.quietest_weekdays:
        lines.append(f"- Usually quieter: {', '.join(plan.quietest_weekdays)}")
    if plan.busiest_weekdays:
        lines.append(f"- Usually busiest: {', '.join(plan.busiest_weekdays)}")
    if plan.arrive_by:
        lines.append(f"- Try to arrive by {plan.arrive_by}")
    if plan.token_cutoff:
        lines.append(f"- Token cut-off around {plan.token_cutoff}")
    if plan.expected_on_site_minutes:
        low, high = plan.expected_on_site_minutes
        lines.append(f"- Expect roughly {low}-{high} minutes at the office")
    if plan.expected_total_days:
        low, high = plan.expected_total_days
        lines.append(f"- Whole process usually takes about {low}-{high} days")
    if plan.typical_trips > 1:
        lines.append(f"- Usually needs about {plan.typical_trips} visits")
    for warning in plan.warnings:
        lines.append(f"- {warning}")
    lines.append(plan.disclaimer)
    return "\n".join(lines)
