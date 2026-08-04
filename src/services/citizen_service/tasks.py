"""Citizen-owned service tracks, document checklists, and task lifecycle.

Two levels, deliberately no more:

    service_track            "Passport Application & Renewal"  3/5 ready
      ├── document           "National Identity Card"
      ├── document           "Birth certificate"
      └── step               "Submit application at a passport office"

A track is a ``citizen_tasks`` row with a null ``parent_task_id``; everything
else hangs off one. Rows created before the hierarchy existed have no parent and
``kind='document'``, so they keep behaving exactly as they did — they are simply
standalone items that belong to no track.
"""

from __future__ import annotations

import asyncio
from typing import Any

from src.infrastructure.db.store import get_store, now_ts
from src.services.analytics_service.aggregator import log_event
from src.services.checklist_service.generator import generate_checklist

TASKS = "citizen_tasks"
TASK_EVENTS = "task_events"

KIND_TRACK = "service_track"
KIND_DOCUMENT = "document"
KIND_STEP = "step"
KIND_CUSTOM = "custom"

VALID_KINDS = {KIND_TRACK, KIND_DOCUMENT, KIND_STEP, KIND_CUSTOM}

# Human labels for service slugs, reused for track titles.
_SERVICE_TITLES: dict[str, str] = {}


def _service_title(service: str) -> str:
    """Readable track title for a service slug, from the services catalog."""
    if not _SERVICE_TITLES:
        try:
            from pathlib import Path

            import yaml

            root = Path(__file__).resolve().parents[3]
            data = yaml.safe_load((root / "config" / "services.yaml").read_text(encoding="utf-8"))
            for entry in data.get("services", []):
                _SERVICE_TITLES[entry["id"]] = entry.get("name", entry["id"])
        except Exception:  # pragma: no cover - catalog is optional
            _SERVICE_TITLES["__loaded__"] = ""
    return _SERVICE_TITLES.get(service) or service.replace("_", " ").title()


async def _event(task: dict, event_type: str, *, user_id: str, meta: dict | None = None) -> None:
    store = get_store()
    await store.insert(TASK_EVENTS, {
        "task_id": task.get("id"),
        "user_id": user_id,
        "event_type": event_type,
        "meta": meta or {},
        "created_at": now_ts(),
    })


async def list_tasks(
    user_id: str,
    *,
    status: str | None = None,
    service: str | None = None,
    kind: str | None = None,
    parent_task_id: str | None = None,
) -> list[dict]:
    store = get_store()
    rows = await store.list(TASKS, where={"user_id": user_id}, order_by="created_at", desc=False)
    rows = [row for row in rows if row.get("status") != "deleted"]
    if status:
        rows = [row for row in rows if row.get("status") == status]
    if service:
        rows = [row for row in rows if row.get("service") == service]
    if kind:
        rows = [row for row in rows if (row.get("kind") or KIND_DOCUMENT) == kind]
    if parent_task_id is not None:
        rows = [row for row in rows if row.get("parent_task_id") == parent_task_id]
    return rows


async def create_task(
    user_id: str,
    title: str,
    *,
    description: str = "",
    service: str | None = None,
    application_id: str | None = None,
    checklist_item: str | None = None,
    priority: str = "normal",
    due_at: float | None = None,
    source: str = "citizen",
    district: str | None = None,
    office: str | None = None,
    parent_task_id: str | None = None,
    kind: str = KIND_DOCUMENT,
    prerequisite_of: str | None = None,
    target_date: float | None = None,
    lead_time_days: int | None = None,
    position: int = 0,
) -> dict:
    if kind not in VALID_KINDS:
        raise ValueError(f"Unsupported task kind: {kind}")
    # Two levels only: a child may never itself be a parent.
    if parent_task_id:
        parent = await _owned(parent_task_id, user_id)
        if not parent:
            raise ValueError("Parent task not found")
        if parent.get("parent_task_id"):
            raise ValueError("Tasks nest at most two levels deep")
    store = get_store()
    row = await store.insert(TASKS, {
        "user_id": user_id,
        "parent_task_id": parent_task_id,
        "kind": kind,
        "service": service,
        "application_id": application_id,
        "checklist_item": checklist_item,
        "title": title.strip(),
        "description": description.strip(),
        "status": "open",
        "priority": priority,
        "due_at": due_at,
        "target_date": target_date,
        "lead_time_days": lead_time_days,
        "prerequisite_of": prerequisite_of,
        "position": position,
        "source": source,
        "district": district,
        "office": office,
        "completed_at": None,
        "created_at": now_ts(),
        "updated_at": now_ts(),
    })
    await _event(row, "created", user_id=user_id)
    await log_event(
        "task_created", service=service, district=district, user_id=user_id,
        meta={"task_id": row["id"], "kind": kind},
        idempotency_key=f"task:{row['id']}:created",
    )
    return row


async def _owned(task_id: str, user_id: str) -> dict | None:
    row = await get_store().get(TASKS, task_id)
    if not row or row.get("user_id") != user_id or row.get("status") == "deleted":
        return None
    return row


async def update_task(task_id: str, user_id: str, patch: dict[str, Any]) -> dict | None:
    row = await _owned(task_id, user_id)
    if not row:
        return None
    allowed = {"title", "description", "priority", "due_at", "service", "district",
               "office", "target_date", "lead_time_days", "position"}
    changes = {key: value for key, value in patch.items() if key in allowed and value is not None}
    if "title" in changes:
        changes["title"] = str(changes["title"]).strip()
    if not changes:
        return row
    changes["updated_at"] = now_ts()
    await get_store().update(TASKS, task_id, changes)
    updated = await get_store().get(TASKS, task_id) or row
    await _event(updated, "updated", user_id=user_id, meta={"fields": sorted(changes)})
    return updated


async def set_task_status(task_id: str, user_id: str, status: str) -> dict | None:
    """Complete or reopen a task.

    Completing a track cascades to its open children, because a citizen marking
    "passport done" means the whole thing is finished. Completing a child never
    silently completes its parent — see ``track_progress`` for the prompt the UI
    shows instead.
    """
    if status not in {"open", "completed"}:
        raise ValueError("Unsupported task status")
    row = await _owned(task_id, user_id)
    if not row:
        return None
    store = get_store()
    stamp = now_ts()
    patch = {"status": status, "completed_at": stamp if status == "completed" else None,
             "updated_at": stamp}
    await store.update(TASKS, task_id, patch)
    updated = await store.get(TASKS, task_id) or row

    if (row.get("kind") or KIND_DOCUMENT) == KIND_TRACK and status == "completed":
        for child in await list_tasks(user_id, parent_task_id=task_id, status="open"):
            await store.update(TASKS, child["id"], {
                "status": "completed", "completed_at": stamp, "updated_at": stamp,
            })
            await _event(child, "completed", user_id=user_id, meta={"cascaded_from": task_id})

    await _event(updated, status, user_id=user_id)
    await log_event(
        "task_completed" if status == "completed" else "task_reopened",
        service=updated.get("service"), district=updated.get("district"),
        user_id=user_id, meta={"task_id": task_id, "kind": updated.get("kind")},
        idempotency_key=f"task:{task_id}:{status}:{updated.get('updated_at')}",
    )
    return updated


async def delete_task(task_id: str, user_id: str) -> bool:
    """Soft-delete a task. Deleting a track also removes its children."""
    row = await _owned(task_id, user_id)
    if not row:
        return False
    store = get_store()
    stamp = now_ts()
    await store.update(TASKS, task_id, {"status": "deleted", "updated_at": stamp})
    if (row.get("kind") or KIND_DOCUMENT) == KIND_TRACK:
        for child in await list_tasks(user_id, parent_task_id=task_id):
            await store.update(TASKS, child["id"], {"status": "deleted", "updated_at": stamp})
    updated = await store.get(TASKS, task_id) or row
    await _event(updated, "deleted", user_id=user_id)
    return True


# ── Tracks ────────────────────────────────────────────────────────────────────

def _progress(children: list[dict]) -> dict:
    """Completion rollup for a track's children."""
    live = [c for c in children if c.get("status") != "deleted"]
    done = [c for c in live if c.get("status") == "completed"]
    required = [c for c in live if c.get("priority") == "high"]
    required_open = [c for c in required if c.get("status") != "completed"]
    total = len(live)
    return {
        "total": total,
        "done": len(done),
        "open": total - len(done),
        "required_total": len(required),
        "required_remaining": len(required_open),
        "percent": round(100 * len(done) / total) if total else 0,
        # The UI prompts to close the track once nothing required is outstanding.
        "ready_to_complete": total > 0 and not required_open,
    }


async def get_track(user_id: str, track_id: str) -> dict | None:
    """One track with its children, progress rollup, and next action."""
    track = await _owned(track_id, user_id)
    if not track:
        return None
    children = await list_tasks(user_id, parent_task_id=track_id)
    children.sort(key=lambda c: (c.get("position") or 0, c.get("created_at") or 0))
    progress = _progress(children)
    next_open = next(
        (c for c in children if c.get("status") == "open" and c.get("priority") == "high"),
        next((c for c in children if c.get("status") == "open"), None),
    )
    return {
        **track,
        "children": children,
        "documents": [c for c in children if (c.get("kind") or KIND_DOCUMENT) == KIND_DOCUMENT],
        "steps": [c for c in children if c.get("kind") == KIND_STEP],
        "progress": progress,
        "next_action": next_open,
    }


async def list_tracks(user_id: str, *, include_completed: bool = True) -> list[dict]:
    """Every service track for a citizen, each with its progress rollup."""
    tracks = await list_tasks(user_id, kind=KIND_TRACK)
    if not include_completed:
        tracks = [t for t in tracks if t.get("status") != "completed"]
    all_children = await list_tasks(user_id)
    by_parent: dict[str, list[dict]] = {}
    for row in all_children:
        parent = row.get("parent_task_id")
        if parent:
            by_parent.setdefault(parent, []).append(row)
    out = []
    for track in tracks:
        children = sorted(
            by_parent.get(track["id"], []),
            key=lambda c: (c.get("position") or 0, c.get("created_at") or 0),
        )
        out.append({**track, "children": children, "progress": _progress(children)})
    return out


async def orphan_tasks(user_id: str) -> list[dict]:
    """Standalone tasks that belong to no track (custom items and legacy rows)."""
    rows = await list_tasks(user_id)
    return [r for r in rows
            if not r.get("parent_task_id") and (r.get("kind") or KIND_DOCUMENT) != KIND_TRACK]


async def instantiate_checklist(
    user_id: str,
    service: str,
    *,
    district: str | None = None,
    application_id: str | None = None,
    target_date: float | None = None,
    include_steps: bool = True,
) -> list[dict]:
    """Create a service track with its document checklist and journey steps.

    Idempotent: calling it again for the same service reuses the existing track
    and only adds items that are genuinely missing.
    """
    checklist = await generate_checklist(service, district)
    existing = await list_tasks(user_id, service=service)

    track = next(
        (row for row in existing
         if (row.get("kind") or KIND_DOCUMENT) == KIND_TRACK
         and row.get("application_id") == application_id),
        None,
    )
    created: list[dict] = []
    if track is None:
        track = await create_task(
            user_id,
            _service_title(service),
            description=f"Everything you need for {_service_title(service).lower()}.",
            service=service,
            application_id=application_id,
            kind=KIND_TRACK,
            priority="high",
            source="official",
            district=district,
            target_date=target_date,
        )
        created.append(track)
    elif target_date and not track.get("target_date"):
        await get_store().update(TASKS, track["id"], {
            "target_date": target_date, "updated_at": now_ts(),
        })

    # Existing children keyed by their checklist label so re-instantiating is safe.
    children = await list_tasks(user_id, parent_task_id=track["id"])
    existing_keys = {(c.get("kind"), c.get("checklist_item")) for c in children}
    # Legacy flat rows for this service (pre-hierarchy) count as already present,
    # so an upgraded deployment does not duplicate a citizen's existing items.
    existing_keys |= {
        (KIND_DOCUMENT, row.get("checklist_item"))
        for row in existing
        if not row.get("parent_task_id") and (row.get("kind") or KIND_DOCUMENT) == KIND_DOCUMENT
    }

    position = len(children)
    for item in checklist.get("items", []):
        label = item.get("label", "Checklist item")
        if (KIND_DOCUMENT, label) in existing_keys:
            continue
        created.append(await create_task(
            user_id,
            label,
            description=item.get("description", ""),
            service=service,
            application_id=application_id,
            checklist_item=label,
            parent_task_id=track["id"],
            kind=KIND_DOCUMENT,
            priority="high" if item.get("required", True) else "normal",
            source=item.get("source", "official"),
            district=district,
            position=position,
        ))
        position += 1

    if include_steps:
        for step in checklist.get("journey", []):
            if (KIND_STEP, step) in existing_keys:
                continue
            created.append(await create_task(
                user_id,
                step,
                service=service,
                application_id=application_id,
                checklist_item=step,
                parent_task_id=track["id"],
                kind=KIND_STEP,
                priority="normal",
                source="official",
                district=district,
                position=position,
            ))
            position += 1

    return created


async def action_center(user_id: str) -> dict:
    """One owner-scoped payload for the citizen's "My Services" surface."""
    from src.services.citizen_service.applications import list_applications
    from src.services.citizen_service.service_tracker import list_reminders
    from src.services.notification_service.notifier import list_notifications

    tasks, applications, reminders, notifications = await asyncio.gather(
        list_tasks(user_id),
        list_applications(user_id),
        list_reminders(user_id),
        list_notifications(user_id, unread_only=True),
    )
    tracks = await list_tracks(user_id)
    standalone = [t for t in tasks
                  if not t.get("parent_task_id")
                  and (t.get("kind") or KIND_DOCUMENT) != KIND_TRACK]
    open_tasks = [row for row in tasks
                  if row.get("status") == "open"
                  and (row.get("kind") or KIND_DOCUMENT) != KIND_TRACK]

    # Next actions favour required items from tracks that are furthest along, so
    # the citizen finishes something rather than starting everything.
    def _rank(task: dict) -> tuple:
        track = next((t for t in tracks if t["id"] == task.get("parent_task_id")), None)
        percent = track["progress"]["percent"] if track else 0
        return (0 if task.get("priority") == "high" else 1, -percent, task.get("position") or 0)

    return {
        # `tasks` stays flat for backwards compatibility with existing clients.
        "tasks": tasks,
        "tracks": tracks,
        "standalone_tasks": standalone,
        "open_task_count": len(open_tasks),
        "applications": applications,
        "pending_reminders": reminders,
        "unread_notifications": notifications,
        "next_actions": sorted(open_tasks, key=_rank)[:5],
    }
