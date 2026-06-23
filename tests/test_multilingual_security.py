"""Multilingual + privacy/security evals (plan §6, §9, §12, §15)."""

from src.agents.language import base_language, detect_language
from src.infrastructure.security.pii_mask import has_pii, mask_pii


def test_language_detection():
    assert detect_language("How do I renew my passport?") == "en"
    assert detect_language("ගමන් බලපත්‍රය අලුත් කරන්නේ කෙසේද?") == "si"
    assert detect_language("கடவுச்சீட்டை புதுப்பிப்பது எப்படி?") == "ta"


def test_singlish_and_tanglish_detection():
    assert detect_language("passport eka renew karanne kohomada") == "singlish"
    assert detect_language("mata NIC ekak ganna") == "singlish"
    assert detect_language("epdi passport apply panna") == "tanglish"
    # English with the word 'renew' must NOT be misread as Singlish.
    assert detect_language("how to renew passport") == "en"


def test_base_language_collapse():
    assert base_language("singlish") == "si"
    assert base_language("tanglish") == "ta"
    assert base_language("en") == "en"


def test_pii_masking_before_embedding():
    # Synthetic, non-real identifiers.
    text = "Contact me at test@example.com or 0771234500"
    assert has_pii(text)
    masked = mask_pii(text)
    assert "test@example.com" not in masked.text
    assert "0771234500" not in masked.text
    assert masked.mapping  # mapping kept for the separate secure store


def test_guest_session_no_registration(client):
    r = client.post("/citizens/guest")
    assert r.status_code == 200
    assert r.json()["user_id"].startswith("guest-")


def test_accessibility_voice_fallback_endpoint(client):
    # Full task completion via voice path must be reachable.
    r = client.post(
        "/voice/ask", json={"text": "hello", "language": "en"}, headers={"X-User-Id": "guest-acc"}
    )
    assert r.status_code == 200
