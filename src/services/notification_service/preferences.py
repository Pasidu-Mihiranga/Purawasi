"""Per-citizen notification consent, channel, timezone, and quiet-hour policy."""

from __future__ import annotations

from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from src.infrastructure.db.store import get_store, now_ts

PREFERENCES = "notification_preferences"
DEFAULTS = {
    "locale": "en",
    "timezone": "Asia/Colombo",
    "quiet_start_minute": 22 * 60,
    "quiet_end_minute": 7 * 60,
    "channels": {"in_app": True, "email": False, "push": False},
    "consent": True,
}


def validate_timezone(value: str) -> str:
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError):
        raise ValueError(f"Unknown IANA timezone: {value}") from None
    return value


async def get_preferences(user_id: str) -> dict:
    row = await get_store().list(PREFERENCES, where={"user_id": user_id}, limit=1)
    result = {**DEFAULTS, "channels": dict(DEFAULTS["channels"]), "user_id": user_id}
    if row:
        result.update(row[0])
        result["channels"] = {**DEFAULTS["channels"], **(row[0].get("channels") or {})}
    return result


async def save_preferences(user_id: str, patch: dict) -> dict:
    if "timezone" in patch:
        validate_timezone(patch["timezone"])
    if "channels" in patch:
        normalized_channels = {
            channel: bool(enabled)
            for channel, enabled in patch["channels"].items()
            if channel in DEFAULTS["channels"]
        }
        # Keep the preference visible, but do not promise delivery until a push
        # provider adapter is implemented and exercised end to end.
        normalized_channels["push"] = False
        patch["channels"] = normalized_channels
    store = get_store()
    rows = await store.list(PREFERENCES, where={"user_id": user_id}, limit=1)
    if rows:
        await store.update(PREFERENCES, rows[0]["id"], {**patch, "updated_at": now_ts()})
    else:
        await store.insert(PREFERENCES, {**DEFAULTS, **patch, "user_id": user_id, "updated_at": now_ts()})
    return await get_preferences(user_id)


def _in_quiet_window(local: datetime, start: int, end: int) -> bool:
    minute = local.hour * 60 + local.minute
    if start == end:
        return False
    if start < end:
        return start <= minute < end
    return minute >= start or minute < end


def next_quiet_end(now: datetime, *, start: int, end: int) -> datetime:
    """Return the next local quiet-window end as an aware UTC datetime."""
    local = now
    if local.tzinfo is None:
        local = local.replace(tzinfo=UTC)
    minute = local.hour * 60 + local.minute
    end_hour, end_minute = divmod(end, 60)
    target_date = local.date()
    if start > end and minute >= start:
        target_date += timedelta(days=1)
    elif start < end and minute >= end:
        target_date += timedelta(days=1)
    target = datetime.combine(target_date, time(end_hour, end_minute), tzinfo=local.tzinfo)
    if target <= local:
        target += timedelta(days=1)
    return target.astimezone(UTC)


async def delivery_decision(user_id: str, channel: str, now: float | None = None) -> tuple[str, float | None]:
    """Return (deliver|wait|suppress, next_attempt_epoch)."""
    prefs = await get_preferences(user_id)
    if not prefs.get("consent", True) or not prefs.get("channels", {}).get(channel, False):
        return "suppress", None
    if channel == "in_app":
        return "deliver", None
    zone = ZoneInfo(validate_timezone(prefs["timezone"]))
    current = datetime.fromtimestamp(now if now is not None else now_ts(), UTC)
    local = current.astimezone(zone)
    if _in_quiet_window(local, prefs["quiet_start_minute"], prefs["quiet_end_minute"]):
        next_time = next_quiet_end(
            local,
            start=prefs["quiet_start_minute"],
            end=prefs["quiet_end_minute"],
        )
        return "wait", next_time.timestamp()
    return "deliver", None
