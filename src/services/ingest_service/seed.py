"""Idempotent seeding of the baseline KB, CAG cache, and domain tables (plan §8).

Used both by ``scripts/seed_services.py`` and by API startup (in-memory mode) so
the product works with zero external infra.
"""

from __future__ import annotations

from pathlib import Path

import yaml

from src.infrastructure.config import settings
from src.infrastructure.db.qdrant import get_qdrant
from src.infrastructure.log import get_logger
from src.services.chat_service.cag import add_to_cache
from src.services.ingest_service.pipeline import ingest_text

log = get_logger(__name__)

ROOT = Path(__file__).resolve().parents[3]
CONFIG = ROOT / "config"


def seed_kb(force: bool = False) -> int:
    qdrant = get_qdrant()
    if not force and qdrant.count(settings.qdrant_kb_collection) > 0:
        log.info("KB already populated; skipping seed")
        return 0
    data = yaml.safe_load((CONFIG / "kb_seed.yaml").read_text())
    n = 0
    for entry in data.get("entries", []):
        n += ingest_text(
            entry["text"],
            service=entry["service"],
            source_url=entry.get("source_url", "seed"),
            title=entry.get("title", entry["service"]),
            source="official",
        )
    log.info(f"Seeded KB with {n} chunks")
    return n


def seed_cag(force: bool = False) -> int:
    qdrant = get_qdrant()
    if not force and qdrant.count(settings.qdrant_cag_collection) > 0:
        return 0
    data = yaml.safe_load((CONFIG / "faqs.yaml").read_text())
    n = 0
    for faq in data.get("faqs", []):
        add_to_cache(faq["question"], faq["answer"].strip(), faq.get("service"))
        n += 1
    log.info(f"Seeded CAG cache with {n} FAQs")
    return n


async def seed_domain() -> None:
    """Seed services / districts / offices into the relational store."""
    from src.infrastructure.db.store import get_store

    store = get_store()
    # Operations priors are seeded independently of the services table so an
    # existing deployment picks them up without a forced re-seed.
    await _seed_operations()
    if await store.count("services") > 0:
        return
    services = yaml.safe_load((CONFIG / "services.yaml").read_text())["services"]
    for s in services:
        await store.insert("services", {"id": s["id"], "name": s["name"],
                                        "department": s.get("department")})
    districts_cfg = yaml.safe_load((CONFIG / "districts.yaml").read_text())
    for d in districts_cfg.get("districts", []):
        await store.insert("districts", {"name": d})
    for o in districts_cfg.get("offices", []):
        await store.insert("offices", o)
    log.info("Seeded services, districts, and offices")


async def _seed_operations() -> None:
    """Seed visit-timing priors. Never fatal — the advisor degrades to the YAML."""
    try:
        from src.services.timing_service.catalog import seed_service_operations

        await seed_service_operations()
    except Exception as exc:  # pragma: no cover - optional enrichment
        log.debug(f"Service operations seed skipped: {exc}")


def seed_all() -> None:
    seed_kb()
    seed_cag()
