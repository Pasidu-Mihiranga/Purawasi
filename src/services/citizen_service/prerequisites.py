"""Document prerequisites — checklist items that are themselves a service.

"Bring your birth certificate" is not one line on a checklist when the citizen
does not have one: it is a separate application, at a different department, with
its own queue and its own lead time. This module turns that hidden dependency
into an explicit nested track and a realistic critical path.

Depth is capped (``meta.max_depth``) and a visited set breaks cycles, because
the real dependency graph genuinely contains them — a passport needs an NIC,
and replacing a lost NIC can need a passport as supporting identity.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

import yaml

from src.infrastructure.log import get_logger

log = get_logger(__name__)

ROOT = Path(__file__).resolve().parents[3]
PREREQUISITES_YAML = ROOT / "config" / "service_prerequisites.yaml"


@dataclass
class Prerequisite:
    """A checklist item that is obtained by completing another service."""

    item: str
    issued_by: str
    department: str
    lead_time_days: int


@dataclass
class PlanNode:
    service: str
    item: str | None
    department: str | None
    lead_time_days: int
    depth: int
    children: list[PlanNode] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "service": self.service,
            "item": self.item,
            "department": self.department,
            "lead_time_days": self.lead_time_days,
            "depth": self.depth,
            "children": [c.to_dict() for c in self.children],
        }


def _normalize(label: str) -> str:
    """Loose key so a checklist label and a mapping entry match despite
    punctuation or case drift."""
    return "".join(ch for ch in label.lower() if ch.isalnum())


@lru_cache
def _raw() -> dict:
    try:
        return yaml.safe_load(PREREQUISITES_YAML.read_text(encoding="utf-8")) or {}
    except FileNotFoundError:  # pragma: no cover - config is optional
        log.warning("service_prerequisites.yaml missing; prerequisite chains disabled")
        return {}


def meta() -> dict:
    data = dict(_raw().get("meta") or {})
    data.setdefault("max_depth", 2)
    data.setdefault("provenance", "synthetic_prior")
    return data


def max_depth() -> int:
    return int(meta()["max_depth"])


@lru_cache
def _index() -> dict[str, dict[str, Prerequisite]]:
    """service -> normalized item label -> Prerequisite."""
    out: dict[str, dict[str, Prerequisite]] = {}
    for service, entries in (_raw().get("prerequisites") or {}).items():
        bucket: dict[str, Prerequisite] = {}
        for entry in entries or []:
            item = entry.get("item")
            issued_by = entry.get("issued_by")
            if not item or not issued_by:
                continue
            bucket[_normalize(item)] = Prerequisite(
                item=item,
                issued_by=issued_by,
                department=entry.get("department", ""),
                lead_time_days=int(entry.get("lead_time_days") or 0),
            )
        if bucket:
            out[service] = bucket
    return out


def prerequisites_for(service: str) -> list[Prerequisite]:
    return list(_index().get(service, {}).values())


def resolve_item(service: str, item_label: str) -> Prerequisite | None:
    """The service that issues ``item_label``, if it is a known prerequisite."""
    return _index().get(service, {}).get(_normalize(item_label))


def build_plan(service: str, *, depth: int = 0,
               visited: frozenset[str] | None = None) -> PlanNode:
    """Expand the prerequisite tree for a service.

    Cycles are broken by ``visited`` and depth is bounded by ``meta.max_depth``,
    so a genuinely circular dependency truncates instead of recursing forever.
    """
    visited = visited or frozenset()
    node = PlanNode(service=service, item=None, department=None,
                    lead_time_days=0, depth=depth)
    if depth >= max_depth() or service in visited:
        return node
    next_visited = visited | {service}
    for prereq in prerequisites_for(service):
        if prereq.issued_by in next_visited:
            # Already somewhere above us in this branch: stop rather than loop.
            continue
        child = build_plan(prereq.issued_by, depth=depth + 1, visited=next_visited)
        child.item = prereq.item
        child.department = prereq.department
        child.lead_time_days = prereq.lead_time_days
        node.children.append(child)
    return node


def critical_path_days(node: PlanNode) -> int:
    """Working days for the longest dependency chain under ``node``.

    Prerequisites can be pursued in parallel, so the chain that takes longest
    determines the realistic total — not the sum of every branch.
    """
    if not node.children:
        return node.lead_time_days
    return node.lead_time_days + max(critical_path_days(c) for c in node.children)


def flatten(node: PlanNode) -> list[PlanNode]:
    """Depth-first list of every node below ``node`` (excluding the root)."""
    out: list[PlanNode] = []
    for child in node.children:
        out.append(child)
        out.extend(flatten(child))
    return out


def start_by(target: date, lead_time_days: int) -> date:
    """Latest working day to start something that needs ``lead_time_days``.

    Counts backwards in *working* days, so a three-day lead time spanning a
    weekend correctly starts more than three calendar days early.
    """
    from src.services.timing_service import calendar as work_calendar

    current = target
    remaining = max(0, lead_time_days)
    while remaining > 0:
        current -= timedelta(days=1)
        if not work_calendar.is_government_closed(current):
            remaining -= 1
    # Landing on a closed day would tell the citizen to start when nothing is open.
    while work_calendar.is_government_closed(current):
        current -= timedelta(days=1)
    return current


async def spawn_prerequisite_track(
    user_id: str,
    parent_task_id: str,
    *,
    district: str | None = None,
) -> dict | None:
    """Turn "I don't have this document" into its own nested service track.

    Returns the created track detail, or ``None`` when the item is not a known
    prerequisite (an ordinary document the citizen simply has to fetch).
    """
    from src.services.citizen_service import tasks as task_service

    parent = await task_service._owned(parent_task_id, user_id)
    if not parent:
        return None
    parent_service = parent.get("service")
    label = parent.get("checklist_item") or parent.get("title") or ""
    if not parent_service:
        return None
    prereq = resolve_item(parent_service, label)
    if not prereq:
        return None
    # Do not spawn a track for a service the citizen is already pursuing.
    existing = await task_service.list_tracks(user_id)
    already = next((t for t in existing if t.get("service") == prereq.issued_by), None)
    if already:
        await _link(user_id, parent_task_id, already["id"], prereq)
        return await task_service.get_track(user_id, already["id"])

    await task_service.instantiate_checklist(
        user_id, prereq.issued_by, district=district, include_steps=False,
    )
    tracks = await task_service.list_tracks(user_id)
    spawned = next((t for t in tracks if t.get("service") == prereq.issued_by), None)
    if not spawned:
        return None
    await _link(user_id, parent_task_id, spawned["id"], prereq)
    return await task_service.get_track(user_id, spawned["id"])


async def _link(user_id: str, blocked_task_id: str, track_id: str,
                prereq: Prerequisite) -> None:
    """Record that ``track_id`` exists to unblock ``blocked_task_id``."""
    from src.infrastructure.db.store import get_store, now_ts
    from src.services.citizen_service.tasks import TASKS

    store = get_store()
    await store.update(TASKS, track_id, {
        "prerequisite_of": blocked_task_id,
        "lead_time_days": prereq.lead_time_days,
        "updated_at": now_ts(),
    })
    await store.update(TASKS, blocked_task_id, {
        "lead_time_days": prereq.lead_time_days,
        "updated_at": now_ts(),
    })


async def blocked_items(user_id: str, service: str) -> list[dict]:
    """Open checklist items for ``service`` that are really separate services."""
    from src.services.citizen_service import tasks as task_service

    tracks = await task_service.list_tracks(user_id)
    track = next((t for t in tracks if t.get("service") == service), None)
    if not track:
        return []
    out = []
    for child in track.get("children", []):
        if child.get("status") != "open":
            continue
        label = child.get("checklist_item") or child.get("title") or ""
        prereq = resolve_item(service, label)
        if prereq:
            out.append({
                "task_id": child["id"],
                "item": prereq.item,
                "issued_by": prereq.issued_by,
                "department": prereq.department,
                "lead_time_days": prereq.lead_time_days,
            })
    return out
