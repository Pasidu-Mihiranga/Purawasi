"""Office Routing (plan §5.2) — local district office first, then regional/HQ fallback."""

from __future__ import annotations

from src.infrastructure.db.store import get_store

_HQ_MARKERS = ("head office", "headoffice", "battaramulla", "colombo 10", "suhurupaya")


def _is_head_office(name: str, address: str) -> bool:
    blob = f"{name} {address}".lower()
    return any(m in blob for m in _HQ_MARKERS)


def _office_row_key(row: dict) -> str:
    """Stable key for deduping seed/demo duplicates (same name + address)."""
    name = (row.get("name") or "").strip().lower()
    address = (row.get("address") or "").strip().lower()
    district = (row.get("district") or "").strip().lower()
    return f"{name}|{address}|{district}"


def _dedupe_rows(rows: list[dict]) -> list[dict]:
    seen: set[str] = set()
    out: list[dict] = []
    for row in rows:
        key = _office_row_key(row)
        if key in seen:
            continue
        seen.add(key)
        out.append(row)
    return out


async def find_offices(service: str, district: str | None = None) -> list[dict]:
    store = get_store()
    all_rows = _dedupe_rows(await store.list("offices", where={"service": service}))
    if not all_rows:
        return []

    def fmt(r: dict, tag: str | None = None) -> dict:
        name = r.get("name") or ""
        if tag and tag not in name.lower():
            name = f"{name} ({tag})"
        return {
            "name": name,
            "district": r.get("district"),
            "address": r.get("address"),
            "local": tag == "local office",
        }

    if district:
        local = [r for r in all_rows if (r.get("district") or "").lower() == district.lower()]
        if local:
            out = [fmt(r, "local office") for r in local[:3]]
            # Add one HQ only if no local row is already HQ
            if not any(_is_head_office(r.get("name", ""), r.get("address", "")) for r in local):
                hq = [r for r in all_rows if _is_head_office(r.get("name", ""), r.get("address", ""))]
                out.extend(fmt(r, "head office") for r in hq[:1])
            return out

    # No district: prefer regional over pure HQ listing
    regional = [r for r in all_rows if not _is_head_office(r.get("name", ""), r.get("address", ""))]
    picked = regional[:4] if regional else all_rows[:3]
    return [fmt(r) for r in picked]
