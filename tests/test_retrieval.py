"""Hybrid multilingual retrieval and provenance regression tests."""

from src.infrastructure.config import settings
from src.infrastructure.db.qdrant import get_qdrant
from src.services.chat_service.rag import retrieve
from src.services.ingest_service.pipeline import ingest_text


def test_retrieval_honors_service_source_and_language_filters():
    service = "retrieval_contract_service"
    qdrant = get_qdrant()
    try:
        ingest_text(
            "ජාතික හැඳුනුම්පත සඳහා උප්පැන්න සහතිකය සහ ඡායාරූප අවශ්‍ය වේ.",
            service=service, source_url="official-retrieval-fixture",
            source="retrieval-test-official", language="si",
        )
        ingest_text(
            "Community office visit notes for identity card applications.",
            service=service, source_url="community-retrieval-fixture",
            source="retrieval-test-community", language="en",
        )

        results = retrieve(
            "උප්පැන්න සහතිකය හැඳුනුම්පත", service=service,
            source="retrieval-test-official", language="si",
        )
        assert results
        assert results[0].source == "retrieval-test-official"
        assert results[0].language == "si"
        assert results[0].service == service
        assert results[0].citation()["district"] is None
    finally:
        qdrant.delete_by_source(settings.qdrant_kb_collection, "retrieval-test-official")
        qdrant.delete_by_source(settings.qdrant_kb_collection, "retrieval-test-community")


def test_retrieval_deduplicates_identical_chunks_and_preserves_citations():
    service = "retrieval_duplicate_service"
    text = "Passport renewal requires the NIC and birth certificate."
    qdrant = get_qdrant()
    try:
        ingest_text(text, service=service, source_url="duplicate-a", source="retrieval-test-duplicate")
        ingest_text(text, service=service, source_url="duplicate-b", source="retrieval-test-duplicate")

        results = retrieve(
            "passport renewal NIC birth certificate", service=service,
            source="retrieval-test-duplicate",
        )
        assert len(results) == 1
        assert results[0].source_url in {"duplicate-a", "duplicate-b"}
        assert results[0].citation()["service"] == service
    finally:
        qdrant.delete_by_source(settings.qdrant_kb_collection, "retrieval-test-duplicate")
