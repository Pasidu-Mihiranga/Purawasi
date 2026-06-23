"""Form-field extraction from OCR text (plan §4).

Pulls structured fields (NIC, names, dates, addresses) from recognised text for
auto-fill, and reports detected PII so the UI can warn before anything is stored.
"""

from __future__ import annotations

import re

from src.infrastructure.security.pii_mask import EMAIL_RE, NIC_RE, PASSPORT_RE, PHONE_RE

_DATE_RE = re.compile(r"\b(\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{4})\b")
_NAME_RE = re.compile(r"(?:name|නම|பெயர்)\s*[:\-]\s*([A-Za-z .'\u0d80-\u0dff\u0b80-\u0bff]{3,60})",
                      re.IGNORECASE)


def extract_fields(text: str) -> dict:
    fields: dict = {}
    nic = NIC_RE.search(text)
    if nic:
        fields["nic"] = nic.group(0)
    pp = PASSPORT_RE.search(text)
    if pp:
        fields["passport_no"] = pp.group(0)
    phone = PHONE_RE.search(text)
    if phone:
        fields["phone"] = phone.group(0)
    email = EMAIL_RE.search(text)
    if email:
        fields["email"] = email.group(0)
    name = _NAME_RE.search(text)
    if name:
        fields["name"] = name.group(1).strip()
    dates = _DATE_RE.findall(text)
    if dates:
        fields["dates"] = dates[:3]
    return fields


def detected_pii_summary(text: str) -> list[str]:
    found = []
    if NIC_RE.search(text):
        found.append("NIC number")
    if PASSPORT_RE.search(text):
        found.append("passport number")
    if PHONE_RE.search(text):
        found.append("phone number")
    if EMAIL_RE.search(text):
        found.append("email")
    return found
