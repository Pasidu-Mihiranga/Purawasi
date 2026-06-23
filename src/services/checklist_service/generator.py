"""District-aware checklist generation (plan §3, §7).

Layers:
1. Base checklist from ``config/checklists.yaml``.
2. Community-reported additions promoted into the KB (``source: community``),
   surfaced separately and tagged "Reported by other citizens".

Items keep their ``source`` so the UI renders official vs community distinctly.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml

from src.infrastructure.log import get_logger

log = get_logger(__name__)

ROOT = Path(__file__).resolve().parents[3]
CHECKLISTS_YAML = ROOT / "config" / "checklists.yaml"


@lru_cache
def _base() -> dict:
    return yaml.safe_load(CHECKLISTS_YAML.read_text()).get("checklists", {})


def base_checklist(service: str) -> dict:
    return _base().get(service, {})


async def community_additions(service: str, district: str | None) -> list[dict]:
    """Pull promoted community items for this service/district from the store."""
    from src.infrastructure.db.store import get_store

    store = get_store()
    where = {"service": service, "status": "promoted"}
    rows = await store.list("enrichment_queue", where=where)
    out = []
    for r in rows:
        if district and r.get("district") and r["district"] != district:
            continue
        out.append({
            "label": r.get("description", "")[:80],
            "description": r.get("description", ""),
            "source": "community",
            "required": False,
            "type": r.get("type"),
        })
    return out


async def generate_checklist(service: str, district: str | None = None) -> dict:
    base = base_checklist(service)
    items = [
        {**it, "source": "official"} for it in base.get("items", [])
    ]
    items += await community_additions(service, district)
    return {
        "service": service,
        "district": district,
        "eligibility": base.get("eligibility", []),
        "items": items,
        "journey": base.get("journey", []),
    }
