"""Seed baseline KB, CAG cache, and domain tables (plan §8).

Usage:
    python -m scripts.seed_services            # seed if empty
    python -m scripts.seed_services --force    # re-seed
"""

from __future__ import annotations

import argparse
import asyncio

from src.infrastructure.log import get_logger
from src.services.ingest_service.seed import seed_cag, seed_domain, seed_kb

log = get_logger(__name__)


async def main(force: bool) -> None:
    seed_kb(force=force)
    seed_cag(force=force)
    await seed_domain()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    asyncio.run(main(args.force))
