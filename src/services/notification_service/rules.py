"""Reminder rules — what is worth telling a citizen, and when.

Before this module the only reminder in the product was the post-visit feedback
prompt, and ``citizen_tasks.due_at`` was written but never read by anything. A
citizen could have five overdue documents and a prerequisite that needed
starting last week, and hear nothing.

Every rule produces a ``Reminder`` with a *stable* idempotency key, so the
minute-by-minute worker can run repeatedly without ever sending twice. Delivery
itself stays the existing outbox's job: this module only decides what is due.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime

from src.infrastructure.db.store import get_store, now_ts
from src.infrastructure.log import get_logger

log = get_logger(__name__)

TASKS = "citizen_tasks"
DAY = 86400.0

# Reminder types a citizen can independently switch off in their preferences.
TASK_DUE = "task_due"
VISIT_PREP = "visit_prep"
PREREQUISITE_LEAD = "prerequisite_lead"
STALLED_TRACK = "stalled_track"
WEEKLY_DIGEST = "weekly_digest"

ALL_TYPES = (TASK_DUE, VISIT_PREP, PREREQUISITE_LEAD, STALLED_TRACK, WEEKLY_DIGEST)

# Tunables. Kept here rather than in params.yaml because they define behaviour
# that tests assert on directly.
DUE_SOON_HOURS = 24
STALLED_AFTER_DAYS = 14
VISIT_PREP_LEAD_HOURS = 24


@dataclass
class Reminder:
    user_id: str
    kind: str
    title: str
    body: str
    idempotency_key: str
    meta: dict

    def as_enqueue_kwargs(self) -> dict:
        return {
            "user_id": self.user_id,
            "title": self.title,
            "body": self.body,
            "idempotency_key": self.idempotency_key,
            "meta": {"type": self.kind, **self.meta},
        }


def _day_key(ts: float) -> str:
    """UTC date stamp — makes a key stable within a day but repeatable later."""
    return datetime.fromtimestamp(ts, UTC).strftime("%Y%m%d")


def _label(service: str | None) -> str:
    return (service or "service").replace("_", " ")


async def _enabled_types(user_id: str) -> set[str]:
    """Reminder types this citizen still wants, defaulting to all of them."""
    store = get_store()
    try:
        rows = await store.list("notification_preferences", where={"user_id": user_id}, limit=1)
    except Exception:  # pragma: no cover - preferences are optional
        return set(ALL_TYPES)
    if not rows:
        return set(ALL_TYPES)
    channels = rows[0].get("channels") or {}
    muted = set(channels.get("muted_reminder_types") or [])
    return {t for t in ALL_TYPES if t not in muted}


# ── Individual rules ──────────────────────────────────────────────────────────

def due_task_reminders(tasks: list[dict], now: float) -> list[Reminder]:
    """Tasks whose due date is imminent or already past.

    This is the rule that finally reads `due_at`.
    """
    out: list[Reminder] = []
    horizon = now + DUE_SOON_HOURS * 3600
    for task in tasks:
        due = task.get("due_at")
        if not due or task.get("status") != "open":
            continue
        if due > horizon:
            continue
        overdue = due < now
        title = (
            f"Overdue: {task.get('title')}" if overdue
            else f"Due soon: {task.get('title')}"
        )
        body = (
            f"This step for your {_label(task.get('service'))} was due "
            f"{_day_key(due)}." if overdue
            else f"This step for your {_label(task.get('service'))} is due within a day."
        )
        out.append(Reminder(
            user_id=task["user_id"],
            kind=TASK_DUE,
            title=title,
            body=body,
            # Keyed by the due date, so rescheduling legitimately re-notifies
            # but a worker restart never double-sends.
            idempotency_key=f"{TASK_DUE}:{task['id']}:{_day_key(due)}",
            meta={"task_id": task["id"], "service": task.get("service"),
                  "overdue": overdue},
        ))
    return out


def visit_prep_reminders(
    reminders: list[dict], tracks: list[dict], now: float
) -> list[Reminder]:
    """The day before a scheduled visit, list what is still unchecked.

    Turning up without the documents is the single most wasteful outcome in the
    whole journey, so this reminder names the missing items rather than just
    saying "your visit is tomorrow".
    """
    out: list[Reminder] = []
    window_end = now + VISIT_PREP_LEAD_HOURS * 3600
    for reminder in reminders:
        remind_at = reminder.get("remind_at")
        if not remind_at or reminder.get("sent"):
            continue
        if not (now <= remind_at <= window_end):
            continue
        service = reminder.get("service")
        track = next((t for t in tracks if t.get("service") == service), None)
        if not track:
            continue
        missing = [
            child for child in track.get("children", [])
            if child.get("status") == "open" and child.get("kind") == "document"
        ]
        if not missing:
            continue
        names = ", ".join(m.get("title", "") for m in missing[:4])
        more = f" and {len(missing) - 4} more" if len(missing) > 4 else ""
        out.append(Reminder(
            user_id=reminder["user_id"],
            kind=VISIT_PREP,
            title=f"{len(missing)} document(s) still unchecked",
            body=(f"Your {_label(service)} visit is coming up. Still unchecked: "
                  f"{names}{more}."),
            idempotency_key=f"{VISIT_PREP}:{reminder['id']}",
            meta={"service": service, "reminder_id": reminder["id"],
                  "missing_count": len(missing),
                  "task_ids": [m["id"] for m in missing]},
        ))
    return out


def prerequisite_lead_reminders(
    tracks: list[dict], now: float, *, today: date | None = None
) -> list[Reminder]:
    """Warn when a prerequisite must start now to hit the target date.

    A birth certificate that takes three working days cannot be started the day
    before the passport appointment. This is the rule that catches that.
    """
    from src.services.citizen_service.prerequisites import start_by

    today = today or datetime.fromtimestamp(now, UTC).date()
    out: list[Reminder] = []
    for track in tracks:
        target = track.get("target_date")
        lead = track.get("lead_time_days")
        if not target or not lead or track.get("status") != "open":
            continue
        target_day = datetime.fromtimestamp(float(target), UTC).date()
        latest_start = start_by(target_day, int(lead))
        if today < latest_start:
            continue  # still plenty of time
        late = today > latest_start
        out.append(Reminder(
            user_id=track["user_id"],
            kind=PREREQUISITE_LEAD,
            title=(f"Start {_label(track.get('service'))} now"
                   if not late else f"{_label(track.get('service'))} is running late"),
            body=(
                f"{_label(track.get('service'))} usually takes about {lead} working "
                f"days. To have it by {target_day.isoformat()} you needed to start "
                f"by {latest_start.isoformat()}."
            ),
            idempotency_key=f"{PREREQUISITE_LEAD}:{track['id']}:{latest_start.isoformat()}",
            meta={"track_id": track["id"], "service": track.get("service"),
                  "latest_start": latest_start.isoformat(), "late": late},
        ))
    return out


def stalled_track_reminders(tracks: list[dict], now: float) -> list[Reminder]:
    """Nudge a track with no activity for a fortnight."""
    out: list[Reminder] = []
    cutoff = now - STALLED_AFTER_DAYS * DAY
    for track in tracks:
        if track.get("status") != "open":
            continue
        progress = track.get("progress") or {}
        if not progress.get("total"):
            continue
        if progress.get("done") == progress.get("total"):
            continue
        last_touch = max(
            float(track.get("updated_at") or track.get("created_at") or 0),
            *[float(c.get("updated_at") or c.get("created_at") or 0)
              for c in track.get("children", [])] or [0.0],
        )
        if last_touch > cutoff:
            continue
        out.append(Reminder(
            user_id=track["user_id"],
            kind=STALLED_TRACK,
            title=f"Still need help with {_label(track.get('service'))}?",
            body=(f"Your {_label(track.get('service'))} checklist has been paused for "
                  f"{STALLED_AFTER_DAYS} days — "
                  f"{progress.get('done', 0)} of {progress.get('total', 0)} done."),
            # One nudge per fortnight window, not one per worker tick.
            idempotency_key=f"{STALLED_TRACK}:{track['id']}:{_day_key(now)}",
            meta={"track_id": track["id"], "service": track.get("service")},
        ))
    return out


def weekly_digest(user_id: str, tracks: list[dict], tasks: list[dict],
                  now: float) -> Reminder | None:
    """One weekly summary instead of a stream of individual nudges."""
    open_tasks = [t for t in tasks
                  if t.get("status") == "open" and t.get("kind") != "service_track"]
    open_tracks = [t for t in tracks if t.get("status") == "open"]
    if not open_tasks and not open_tracks:
        return None
    required = [t for t in open_tasks if t.get("priority") == "high"]
    iso_year, iso_week, _ = datetime.fromtimestamp(now, UTC).isocalendar()
    return Reminder(
        user_id=user_id,
        kind=WEEKLY_DIGEST,
        title="Your week with Purawasi",
        body=(f"{len(open_tracks)} service(s) in progress, {len(open_tasks)} open "
              f"step(s), {len(required)} of them required."),
        idempotency_key=f"{WEEKLY_DIGEST}:{user_id}:{iso_year}W{iso_week:02d}",
        meta={"open_tasks": len(open_tasks), "open_tracks": len(open_tracks)},
    )


# ── Collection ────────────────────────────────────────────────────────────────

async def collect_for_user(user_id: str, *, now: float | None = None,
                           include_digest: bool = False) -> list[Reminder]:
    """Every reminder currently due for one citizen, filtered by preference."""
    from src.services.citizen_service.service_tracker import list_reminders
    from src.services.citizen_service.tasks import list_tasks, list_tracks

    now = now if now is not None else now_ts()
    enabled = await _enabled_types(user_id)
    tasks = await list_tasks(user_id)
    tracks = await list_tracks(user_id)
    visit_reminders = await list_reminders(user_id)

    out: list[Reminder] = []
    if TASK_DUE in enabled:
        out += due_task_reminders(tasks, now)
    if VISIT_PREP in enabled:
        out += visit_prep_reminders(visit_reminders, tracks, now)
    if PREREQUISITE_LEAD in enabled:
        out += prerequisite_lead_reminders(tracks, now)
    if STALLED_TRACK in enabled:
        out += stalled_track_reminders(tracks, now)
    if include_digest and WEEKLY_DIGEST in enabled:
        digest = weekly_digest(user_id, tracks, tasks, now)
        if digest:
            out.append(digest)
    return out


async def process_task_reminders(*, limit: int = 200,
                                 now: float | None = None,
                                 include_digest: bool = False) -> dict[str, int]:
    """Enqueue every due task reminder across citizens with open tasks.

    Bounded by ``limit`` so a growing user base cannot turn the per-minute cron
    into an unbounded table scan.
    """
    from src.services.notification_service.notifier import enqueue_notification

    store = get_store()
    now = now if now is not None else now_ts()
    result = {"scanned_users": 0, "enqueued": 0, "skipped_existing": 0}

    try:
        rows = await store.list(TASKS, where={"status": "open"}, limit=limit)
    except Exception as exc:  # pragma: no cover
        log.warning(f"task reminder scan failed: {exc}")
        return result

    for user_id in dict.fromkeys(r.get("user_id") for r in rows if r.get("user_id")):
        result["scanned_users"] += 1
        try:
            reminders = await collect_for_user(user_id, now=now, include_digest=include_digest)
        except Exception as exc:  # pragma: no cover - one citizen must not break the run
            log.warning(f"reminder collection failed for {user_id}: {exc}")
            continue
        for reminder in reminders:
            existing = await store.list(
                "notification_outbox",
                where={"idempotency_key": reminder.idempotency_key}, limit=1,
            )
            if existing:
                result["skipped_existing"] += 1
                continue
            await enqueue_notification(**reminder.as_enqueue_kwargs())
            result["enqueued"] += 1
    return result
