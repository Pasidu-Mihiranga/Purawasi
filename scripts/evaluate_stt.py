#!/usr/bin/env python3
"""Run a consent-aware STT benchmark from a JSONL manifest.

Audio stays outside Git. The manifest stores hashes, consent status, labels, and
paths supplied by the evaluator. Use ``--dry-run`` in CI to validate the manifest
without loading a model or reading audio.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.voice.evaluation import (  # noqa: E402
    cer,
    evaluate_rows,
    wer,
)
from src.voice.stt import transcribe_detailed  # noqa: E402

REQUIRED_FIELDS = {"sample_id", "audio_path", "language", "reference_text", "consent_status", "split"}
ALLOWED_SPLITS = {"train", "dev", "held_out", "stress"}


def _load_manifest(path: Path) -> list[dict]:
    rows: list[dict] = []
    seen: set[str] = set()
    for line_no, line in enumerate(path.read_text().splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        row = json.loads(line)
        missing = REQUIRED_FIELDS - row.keys()
        if missing:
            raise ValueError(f"{path}:{line_no}: missing fields {sorted(missing)}")
        sample_id = str(row["sample_id"])
        if sample_id in seen:
            raise ValueError(f"{path}:{line_no}: duplicate sample_id {sample_id!r}")
        if row["consent_status"] != "approved":
            raise ValueError(f"{path}:{line_no}: consent_status must be approved")
        if row["split"] not in ALLOWED_SPLITS:
            raise ValueError(f"{path}:{line_no}: invalid split {row['split']!r}")
        seen.add(sample_id)
        rows.append(row)
    if not rows:
        raise ValueError(f"{path}: manifest is empty")
    return rows


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def evaluate(manifest: Path, *, dry_run: bool = False, ui_hint: str = "si") -> dict:
    rows = _load_manifest(manifest)
    output_rows: list[dict] = []
    for row in rows:
        audio_path = Path(row["audio_path"])
        if not audio_path.is_absolute():
            audio_path = (manifest.parent / audio_path).resolve()
        if not audio_path.exists():
            if dry_run:
                output_rows.append({**row, "status": "missing_audio"})
                continue
            raise FileNotFoundError(audio_path)
        expected_hash = row.get("audio_sha256")
        if expected_hash and _sha256(audio_path) != expected_hash:
            raise ValueError(f"{audio_path}: sha256 does not match manifest")
        if dry_run:
            output_rows.append({**row, "status": "validated"})
            continue
        started = time.perf_counter()
        result = transcribe_detailed(
            audio_path.read_bytes(),
            language=row["language"],
            mimetype=row.get("mime_type", "audio/wav"),
            ui_hint=ui_hint,
        )
        output_rows.append({
            **row,
            "status": "scored",
            "hypothesis": result.text,
            "cer": None if row.get("expected_silence") else cer(row["reference_text"], result.text),
            "wer": None if row.get("expected_silence") else wer(row["reference_text"], result.text),
            "engine": result.engine,
            "model_version": result.model_version,
            "quality_score": result.quality_score,
            "needs_confirmation": result.needs_confirmation,
            "rejected_reason": result.rejected_reason,
            "latency_ms": round((time.perf_counter() - started) * 1000, 1),
        })
    return {
        "manifest": str(manifest),
        "dry_run": dry_run,
        "metrics": evaluate_rows(output_rows),
        "rows": output_rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--ui-hint", choices=("si", "ta", "en"), default="si")
    args = parser.parse_args()
    report = evaluate(args.manifest, dry_run=args.dry_run, ui_hint=args.ui_hint)
    payload = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(payload + "\n")
    else:
        print(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
