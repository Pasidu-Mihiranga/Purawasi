"""Seed/rebuild the CAG cache from ``config/faqs.yaml`` (plan §8.1).

Usage:
    python -m scripts.rebuild_cag_cache
"""

from __future__ import annotations

from pathlib import Path

import yaml

from src.infrastructure.log import get_logger
from src.services.chat_service.cag import add_to_cache

log = get_logger(__name__)

ROOT = Path(__file__).resolve().parent.parent
FAQS_YAML = ROOT / "config" / "faqs.yaml"


def main() -> None:
    config = yaml.safe_load(FAQS_YAML.read_text())
    count = 0
    for faq in config.get("faqs", []):
        add_to_cache(faq["question"], faq["answer"].strip(), faq.get("service"))
        count += 1
    log.info(f"CAG cache rebuilt with {count} FAQ entries")


if __name__ == "__main__":
    main()
