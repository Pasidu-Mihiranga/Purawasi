"""Run a reproducible retrieval benchmark over a JSONL query manifest.

The manifest contains queries and expected service/source/text labels, never
citizen data. Use ``--dry-run`` in CI to validate the manifest without Qdrant.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.services.chat_service.rag import retrieve  # noqa: E402

REQUIRED = {"query", "expected_service"}


def load_manifest(path: Path) -> list[dict]:
    rows: list[dict] = []
    for number, raw in enumerate(path.read_text().splitlines(), 1):
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        try:
            row = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError(f"line {number}: invalid JSON: {exc}") from exc
        missing = REQUIRED - row.keys()
        if missing or not isinstance(row["query"], str) or not row["query"].strip():
            raise ValueError(f"line {number}: requires non-empty query and expected_service")
        if not isinstance(row["expected_service"], str):
            raise ValueError(f"line {number}: expected_service must be a string")
        rows.append(row)
    if not rows:
        raise ValueError("retrieval manifest is empty")
    return rows


def evaluate(rows: list[dict], top_k: int) -> dict:
    hits = 0
    results = []
    for row in rows:
        chunks = retrieve(
            row["query"], service=row.get("service"), district=row.get("district"),
            source=row.get("source"), language=row.get("language"), top_k=top_k,
        )
        expected = row["expected_service"]
        hit = any(chunk.service == expected for chunk in chunks[:top_k])
        hits += int(hit)
        results.append({"query": row["query"], "hit": hit, "services": [c.service for c in chunks]})
    return {
        "samples": len(rows), "hits": hits, "recall_at_k": round(hits / len(rows), 4),
        "k": top_k, "results": results,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    rows = load_manifest(args.manifest)
    if args.dry_run:
        print(json.dumps({"valid": True, "samples": len(rows)}, ensure_ascii=False))
    else:
        print(json.dumps(evaluate(rows, max(1, min(args.top_k, 20))), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
