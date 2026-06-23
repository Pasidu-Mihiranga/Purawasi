"""Document-type detection (plan §4).

Classifies OCR'd text into a known Sri Lankan government document type and links
it to the relevant knowledge-base service, so an uploaded document is recognised
("this is a National Identity Card") and the citizen is pointed at the exact
service guidance. Keyword/regex based — deterministic, offline, multilingual
(English + Sinhala + Tamil cues) — with an optional LLM tie-break.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.infrastructure.security.pii_mask import NIC_RE, PASSPORT_RE

# (document_type, label, kb_service, cue keywords across en/si/ta)
_DOC_TYPES: list[tuple[str, str, str, tuple[str, ...]]] = [
    ("nic", "National Identity Card", "nic",
     ("national identity card", "identity card", "n.i.c", "හැඳුනුම්පත", "ජාතික හැඳුනුම්",
      "அடையாள அட்டை", "தேசிய அடையாள")),
    ("passport", "Passport", "passport",
     ("passport", "department of immigration", "ගමන් බලපත", "ආගමන විගමන", "கடவுச்சீட்டு",
      "குடிவரவு")),
    ("birth_certificate", "Birth Certificate", "birth_certificate",
     ("birth certificate", "certificate of birth", "registrar of births", "උප්පැන්න",
      "උපත් සහතික", "பிறப்பு சான்றிதழ்")),
    ("marriage_certificate", "Marriage Certificate", "marriage_certificate",
     ("marriage certificate", "certificate of marriage", "විවාහ සහතික", "திருமண சான்றிதழ்")),
    ("driving_license", "Driving Licence", "vehicle_registration",
     ("driving licence", "driving license", "driver's licence", "රියදුරු බලපත",
      "சாரதி அனுமதிப்பத்திரம்", "driving")),
    ("vehicle_registration", "Vehicle Registration (CR)", "vehicle_registration",
     ("certificate of registration", "vehicle no", "chassis no", "engine no",
      "department of motor traffic", "වාහන ලියාපදිංචි", "வாகனப் பதிவு")),
    ("business_registration", "Business Registration", "business_registration",
     ("business registration", "certificate of incorporation", "registrar of companies",
      "ව්‍යාපාර ලියාපදිංචි", "வணிகப் பதிவு")),
    ("land_deed", "Land Deed", "land_deed",
     ("deed of transfer", "land registry", "notary public", "ඔප්පුව", "ඉඩම් ලියාපදිංචි",
      "காணி உறுதி")),
    ("grama_niladhari", "Grama Niladhari Certificate", "divisional_secretariat",
     ("grama niladhari", "grama niladari", "ග්‍රාම නිලධාරි", "கிராம உத்தியோகத்தர்")),
    ("welfare", "Welfare / Samurdhi / Aswesuma", "welfare",
     ("samurdhi", "aswesuma", "welfare benefit", "සමෘද්ධි", "අස්වැසුම", "சமுர்த்தி")),
]


@dataclass
class DocTypeResult:
    document_type: str | None
    label: str | None
    kb_service: str | None
    confidence: float
    matched: list[str]


def detect_document_type(text: str, fields: dict | None = None) -> DocTypeResult:
    """Best-effort classification of an uploaded document from its OCR text."""
    low = (text or "").lower()
    best: tuple[float, tuple] | None = None
    for dtype, label, kb, cues in _DOC_TYPES:
        hits = [c for c in cues if c.lower() in low]
        score = len(hits)
        # Structured signals strengthen confidence for NIC / passport.
        if dtype == "nic" and NIC_RE.search(text or ""):
            score += 2
        if dtype == "passport" and PASSPORT_RE.search(text or ""):
            score += 2
        if score and (best is None or score > best[0]):
            best = (score, (dtype, label, kb, hits))

    if not best:
        return DocTypeResult(None, None, None, 0.0, [])
    score, (dtype, label, kb, hits) = best
    confidence = min(1.0, round(0.4 + 0.2 * score, 2))
    return DocTypeResult(dtype, label, kb, confidence, hits)
