"""End-to-end multilingual evals (plan §6, language consistency).

Asks for a government service in each language and asserts the streamed answer
comes back in that same language — works whether a synthesis LLM is configured
(real translation) or not (localized fallback copy). This is the regression
guard for the "answer in the asked language" bottleneck.
"""

from tests.conftest import stream_chat

SINHALA = (0x0D80, 0x0DFF)
TAMIL = (0x0B80, 0x0BFF)


def _has(text: str, rng: tuple[int, int]) -> bool:
    return any(rng[0] <= ord(ch) <= rng[1] for ch in text)


def _done(events: list[dict]) -> dict:
    rows = [e for e in events if e.get("type") == "done"]
    assert rows, "no done event"
    return rows[0]


def test_sinhala_service_answer_in_sinhala(client):
    events, answer = stream_chat(
        client, "ගමන් බලපත්‍රයක් අලුත් කරන්නේ කෙසේද?", language="auto"
    )
    done = _done(events)
    assert done["verdict"] in {"proceed", "cache_hit"}
    assert done.get("route") is not None  # route badge present
    assert answer.strip()
    # Answer must be in Sinhala script, never an English-only fallback.
    assert _has(answer, SINHALA), f"expected Sinhala script, got: {answer[:120]}"
    assert not _has(answer, TAMIL)


def test_tamil_service_answer_in_tamil(client):
    events, answer = stream_chat(
        client, "கடவுச்சீட்டை எவ்வாறு புதுப்பிப்பது?", language="auto"
    )
    done = _done(events)
    assert done["verdict"] in {"proceed", "cache_hit"}
    assert answer.strip()
    assert _has(answer, TAMIL), f"expected Tamil script, got: {answer[:120]}"
    assert not _has(answer, SINHALA)


def test_singlish_service_answer_stays_romanized(client):
    events, answer = stream_chat(
        client, "passport eka renew karanne kohomada", language="auto"
    )
    done = _done(events)
    # Detected as romanized Sinhala and mirrored back in Latin (no native script).
    assert answer.strip()
    assert not _has(answer, SINHALA), f"singlish must stay romanized: {answer[:120]}"
    assert not _has(answer, TAMIL)


def test_english_service_answer_in_english(client):
    events, answer = stream_chat(client, "How do I renew my passport?", language="auto")
    done = _done(events)
    assert done["verdict"] in {"proceed", "cache_hit"}
    assert answer.strip()
    assert not _has(answer, SINHALA)
    assert not _has(answer, TAMIL)


def test_language_recorded_on_turn(client):
    events, _ = stream_chat(client, "හැඳුනුම්පතක් ලබා ගන්නේ කෙසේද?", language="auto")
    understanding = [
        e for e in events
        if e.get("type") == "stage" and e.get("stage") == "Understanding"
        and e.get("status") == "done"
    ]
    assert understanding, "no Understanding stage"
    assert "language=si" in (understanding[0].get("detail") or "")
