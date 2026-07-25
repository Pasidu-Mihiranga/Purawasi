"""Per-user personalization (plan §12 extension).

A "universal user" is identified by a stable device UUID (``guest-…`` or a
KYC-claimed id). From that user's tracked ``service_interests`` and recent chat
sessions we derive a lightweight profile and use it to:

  * surface **suggestions** — related services the citizen is likely to need next
    (a curated service-affinity graph), and
  * rank a **news feed** — recent web results filtered to the citizen's services
    and district, like a personalized timeline.

Everything degrades gracefully: no interests → sensible defaults; no Tavily key →
empty feed. Profiles are stored via the relational store (KYC sign-in attaches a
display name), so the same device keeps its history and personalization.
"""

from __future__ import annotations

import time

from src.infrastructure.db.store import get_store, now_ts
from src.infrastructure.log import get_logger
from src.services.citizen_service.service_tracker import list_interests

log = get_logger(__name__)

PROFILES_TABLE = "user_profiles"

# Human labels for service slugs (used in suggestions + news queries).
SERVICE_LABELS: dict[str, str] = {
    "passport": "Passport", "nic": "National Identity Card",
    "birth_certificate": "Birth Certificate", "marriage_certificate": "Marriage Certificate",
    "death_certificate": "Death Certificate", "land_deed": "Land Deed",
    "vehicle_registration": "Vehicle Registration", "driving_licence": "Driving Licence",
    "business_registration": "Business Registration", "welfare": "Aswesuma / Welfare",
    "pensions": "Pensions", "police_clearance": "Police Clearance",
    "dual_citizenship": "Dual Citizenship", "visa": "Visa / ETA", "ird_tax": "Income Tax",
    "epf_etf": "EPF / ETF", "exams": "Exam Results", "foreign_employment": "Foreign Employment",
    "gn_certificate": "GN Certificates", "name_change": "Name / NIC Amendment",
    "attestation": "Document Attestation", "legal_aid": "Legal Aid",
    "senior_citizen": "Senior Citizen ID",
}

# Service-affinity graph: "people who needed X often also need Y". Drives the
# "you might also need" suggestions like a recommendation system.
AFFINITY: dict[str, list[str]] = {
    "passport": ["police_clearance", "dual_citizenship", "visa", "nic"],
    "nic": ["birth_certificate", "gn_certificate", "passport"],
    "birth_certificate": ["nic", "marriage_certificate"],
    "marriage_certificate": ["name_change", "birth_certificate"],
    "vehicle_registration": ["driving_licence", "ird_tax"],
    "driving_licence": ["vehicle_registration", "police_clearance"],
    "business_registration": ["ird_tax", "epf_etf"],
    "ird_tax": ["business_registration", "epf_etf"],
    "epf_etf": ["pensions", "ird_tax"],
    "welfare": ["pensions", "senior_citizen", "gn_certificate"],
    "pensions": ["epf_etf", "senior_citizen", "death_certificate"],
    "foreign_employment": ["police_clearance", "passport", "attestation"],
    "dual_citizenship": ["passport", "attestation"],
    "exams": ["attestation", "foreign_employment"],
    "land_deed": ["legal_aid", "attestation"],
    "death_certificate": ["pensions", "land_deed", "legal_aid"],
    "senior_citizen": ["pensions", "welfare"],
    "visa": ["passport", "police_clearance"],
    "police_clearance": ["foreign_employment", "passport"],
}

# Default suggestions for a brand-new user with no history yet.
_DEFAULT_SUGGESTIONS = ["nic", "passport", "birth_certificate", "driving_licence"]


async def get_or_create_profile(user_id: str) -> dict:
    store = get_store()
    rows = await store.list(PROFILES_TABLE, where={"user_id": user_id}, limit=1)
    if rows:
        return rows[0]
    row = {"user_id": user_id, "display_name": "", "verified": False,
           "district": "", "created_at": now_ts()}
    await store.insert(PROFILES_TABLE, row)
    return row


async def claim_profile(user_id: str, display_name: str, district: str = "") -> dict:
    """KYC sign-in: mark the device user as a verified citizen with a name."""
    store = get_store()
    existing = await store.list(PROFILES_TABLE, where={"user_id": user_id}, limit=1)
    patch = {"display_name": display_name.strip()[:80], "verified": True,
             "district": (district or "").strip()[:60], "claimed_at": now_ts()}
    if existing:
        await store.update(PROFILES_TABLE, existing[0]["id"], patch)
        return {**existing[0], **patch}
    row = {"user_id": user_id, "created_at": now_ts(), **patch}
    return await store.insert(PROFILES_TABLE, row)


async def _top_services(user_id: str, limit: int = 5) -> list[str]:
    """Most-queried services for the user, newest-weighted."""
    try:
        interests = await list_interests(user_id)
    except Exception:
        interests = []
    counts: dict[str, float] = {}
    now = time.time()
    for it in interests:
        svc = it.get("service")
        if not svc:
            continue
        # Recency weight: recent interests count more (half-life ~30 days).
        age_days = max(0.0, (now - float(it.get("created_at") or now)) / 86400)
        counts[svc] = counts.get(svc, 0.0) + 0.5 ** (age_days / 30)
    return [s for s, _ in sorted(counts.items(), key=lambda kv: kv[1], reverse=True)[:limit]]


async def get_profile(user_id: str) -> dict:
    prof = await get_or_create_profile(user_id)
    top = await _top_services(user_id)
    return {
        "user_id": user_id,
        "display_name": prof.get("display_name") or "",
        "verified": bool(prof.get("verified")),
        "district": prof.get("district") or "",
        "top_services": [{"slug": s, "label": SERVICE_LABELS.get(s, s)} for s in top],
        "interests": len(top),
    }


async def build_suggestions(user_id: str, limit: int = 5) -> list[dict]:
    """Related services the user likely needs next (affinity over their history)."""
    top = await _top_services(user_id)
    seen = set(top)
    scored: dict[str, float] = {}
    for rank, svc in enumerate(top):
        for nxt in AFFINITY.get(svc, []):
            if nxt in seen:
                continue
            scored[nxt] = scored.get(nxt, 0.0) + (1.0 / (rank + 1))
    ordered = [s for s, _ in sorted(scored.items(), key=lambda kv: kv[1], reverse=True)]
    if not ordered:
        ordered = [s for s in _DEFAULT_SUGGESTIONS if s not in seen]
    out = []
    for slug in ordered[:limit]:
        label = SERVICE_LABELS.get(slug, slug)
        because = next((SERVICE_LABELS.get(s, s) for s in top if slug in AFFINITY.get(s, [])), None)
        out.append({
            "slug": slug,
            "label": label,
            "reason": f"Often needed with {because}" if because else "Popular service",
            "prompt": f"How do I apply for {label.lower()}?",
        })
    return out


# ── Personalized news feed (web results ranked by the user's profile) ──────────

_FEED_CACHE: dict[str, tuple[float, list[dict]]] = {}
_FEED_TTL = 1800  # 30 min


async def news_feed(user_id: str, limit: int = 6) -> list[dict]:
    cached = _FEED_CACHE.get(user_id)
    if cached and time.time() - cached[0] < _FEED_TTL:
        return cached[1]

    top = await _top_services(user_id)
    prof = await get_or_create_profile(user_id)
    district = prof.get("district") or ""
    labels = [SERVICE_LABELS.get(s, s) for s in top] or ["government services"]
    query = f"Sri Lanka {' '.join(labels[:3])} {district} news update procedure fee 2026".strip()

    items: list[dict] = []
    try:
        from src.services.chat_service.web_research import search

        results = search(query, max_results=limit + 2)
        terms = {t.lower() for t in (labels + [district]) if t}
        for r in results:
            blob = f"{r.title} {r.content}".lower()
            score = sum(1 for t in terms if t and t.lower() in blob)
            items.append({"title": r.title, "url": r.url,
                          "summary": (r.content or "")[:240], "score": score})
        items.sort(key=lambda x: x["score"], reverse=True)
        items = items[:limit]
    except Exception as exc:  # pragma: no cover
        log.debug(f"news feed unavailable: {exc}")
        items = []

    _FEED_CACHE[user_id] = (time.time(), items)
    return items
