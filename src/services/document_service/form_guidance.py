"""Form Guidance agent (plan §4) — per-field help for common government forms."""

from __future__ import annotations

FIELD_GUIDANCE: dict[str, dict[str, str]] = {
    "passport": {
        "full_name": "Enter your name exactly as it appears on your birth certificate.",
        "nic": "Your 12-digit (or 9-digit + V) National Identity Card number.",
        "date_of_birth": "Use the date on your birth certificate (YYYY-MM-DD).",
        "profession": "Your current occupation; students write 'Student'.",
        "service_type": "Choose 'One-day' for urgent travel or 'Normal' for standard processing.",
    },
    "nic": {
        "full_name": "Name as on your birth certificate, certified by the Grama Niladhari.",
        "permanent_address": "Address registered in your electoral records.",
        "date_of_birth": "From your birth certificate (YYYY-MM-DD).",
    },
    "birth_certificate": {
        "child_name": "Full name of the person whose certificate you need.",
        "place_of_birth": "Hospital/town where the birth occurred.",
        "parents_names": "Full names of both parents as registered.",
    },
}


def guidance_for(service: str, fields: list[str] | None = None) -> dict[str, str]:
    table = FIELD_GUIDANCE.get(service, {})
    if not fields:
        return table
    return {f: table[f] for f in fields if f in table}


def autofill_suggestions(service: str, extracted: dict) -> dict:
    """Map extracted OCR fields onto a form's fields where confident."""
    suggestions: dict = {}
    if "name" in extracted:
        suggestions["full_name"] = extracted["name"]
    if "nic" in extracted:
        suggestions["nic"] = extracted["nic"]
    if "dates" in extracted and extracted["dates"]:
        suggestions["date_of_birth"] = extracted["dates"][0]
    return suggestions
