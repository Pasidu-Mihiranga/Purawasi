"""Eligibility checking + missing-document detection (plan §5.2)."""

from __future__ import annotations

from src.services.checklist_service.generator import base_checklist


def check_eligibility(service: str, profile: dict | None = None) -> dict:
    """Return eligibility criteria and a best-effort assessment from profile."""
    base = base_checklist(service)
    criteria = base.get("eligibility", [])
    profile = profile or {}
    notes = []
    eligible = True
    # Light heuristics; full rules can be added per service.
    if service == "nic" and profile.get("age") is not None and profile["age"] < 15:
        eligible = False
        notes.append("NIC applicants must be 15 or older.")
    if service == "passport" and profile.get("citizen") is False:
        eligible = False
        notes.append("A passport requires Sri Lankan citizenship.")
    return {"service": service, "criteria": criteria, "eligible": eligible, "notes": notes}


def detect_missing_documents(service: str, possessed: list[str]) -> list[dict]:
    """Compare what the citizen has against the required checklist items."""
    base = base_checklist(service)
    possessed_lower = {p.lower() for p in possessed}
    missing = []
    for item in base.get("items", []):
        if not item.get("required", True):
            continue
        label = item["label"]
        if not any(tok in possessed_lower or tok in " ".join(possessed_lower)
                   for tok in [label.lower()] + label.lower().split()):
            missing.append({"label": label, "description": item.get("description", "")})
    return missing
