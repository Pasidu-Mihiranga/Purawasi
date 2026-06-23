"""Adaptive Checklist Learning — community-enrichment loop (plan §7).

Flow: citizen report → ``enrichment_queue`` (status=community-reported) →
verification (≥ N independent confirmations for the same service+district, or an
admin confirm) → promotion into the gov KB with ``source: community`` metadata,
preserving official/community separation.
"""

from __future__ import annotations

from src.infrastructure.config import settings
from src.infrastructure.db.store import get_store, now_ts
from src.infrastructure.log import get_logger

log = get_logger(__name__)

QUEUE = "enrichment_queue"


async def submit_report(
    service: str, district: str, type_: str, description: str,
    office: str | None = None, reporter_user_id: str | None = None,
) -> dict:
    """Record a community report. Merges with an existing similar pending item by
    incrementing its confirm count (independent confirmations), else creates new."""
    store = get_store()
    pending = await store.list(QUEUE, where={"service": service, "district": district,
                                             "status": "community-reported"})
    for row in pending:
        if _similar(row.get("description", ""), description) and row.get("type") == type_:
            reporters = set(row.get("reporters", []))
            already = reporter_user_id in reporters
            if reporter_user_id:
                reporters.add(reporter_user_id)
            # confirm_count = distinct reporters, or a simple increment for anonymous.
            if reporters:
                count = len(reporters)
            else:
                count = row.get("confirm_count", 1) + 1
            await store.update(QUEUE, row["id"],
                               {"confirm_count": count, "reporters": list(reporters)})
            row = await store.get(QUEUE, row["id"])
            if not already:
                await _maybe_promote(row)
            return row

    row = await store.insert(QUEUE, {
        "service": service, "district": district, "office": office, "type": type_,
        "description": description, "reporter_user_id": reporter_user_id,
        "reporters": [reporter_user_id] if reporter_user_id else [],
        "status": "community-reported", "confirm_count": 1, "created_at": now_ts(),
    })
    return row


def _similar(a: str, b: str) -> bool:
    ta, tb = set(a.lower().split()), set(b.lower().split())
    if not ta or not tb:
        return False
    return len(ta & tb) / len(ta | tb) > 0.5


async def list_pending() -> list[dict]:
    store = get_store()
    return await store.list(QUEUE, where={"status": "community-reported"},
                            order_by="confirm_count", desc=True)


async def _maybe_promote(row: dict) -> bool:
    if row.get("confirm_count", 0) >= settings.enrichment_confirm_threshold:
        await promote(row["id"], by="auto-threshold")
        return True
    return False


async def promote(report_id: str, by: str = "admin") -> dict | None:
    """Promote a queued item into the KB with community-source metadata."""
    store = get_store()
    row = await store.get(QUEUE, report_id)
    if not row:
        return None
    try:
        from src.services.ingest_service.pipeline import ingest_text

        ingest_text(
            row["description"],
            service=row["service"],
            source_url="community",
            title=f"Community: {row['type']}",
            district=row.get("district"),
            office=row.get("office"),
            source="community",
        )
    except Exception as exc:  # pragma: no cover
        log.warning(f"KB promotion ingest failed: {exc}")
    await store.update(QUEUE, report_id, {"status": "promoted", "promoted_by": by,
                                          "promoted_at": now_ts()})
    log.info(f"Promoted enrichment {report_id} ({by})")
    return await store.get(QUEUE, report_id)


async def reject(report_id: str, by: str = "admin") -> dict | None:
    store = get_store()
    await store.update(QUEUE, report_id, {"status": "rejected", "reviewed_by": by})
    return await store.get(QUEUE, report_id)
