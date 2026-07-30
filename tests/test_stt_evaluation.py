"""Pure STT benchmark metric and manifest contract tests."""

import json
from pathlib import Path

import pytest

from scripts.evaluate_stt import _load_manifest
from src.voice.evaluation import cer, evaluate_rows, normalize_reference, wer


def test_sinhala_normalization_preserves_native_script():
    assert normalize_reference("  NIC, හැඳුනුම්පත! ") == "nic හැඳුනුම්පත"


def test_cer_and_wer_are_zero_for_formatting_only_difference():
    reference = "මගේ ජාතික හැඳුනුම්පත"
    hypothesis = "මගේ, ජාතික හැඳුනුම්පත!"
    assert cer(reference, hypothesis) == 0
    assert wer(reference, hypothesis) == 0


def test_aggregate_reports_silence_false_positive_rate():
    report = evaluate_rows([
        {"reference_text": "හෙලෝ", "hypothesis": "හෙලෝ", "cer": 0.0, "wer": 0.0},
        {"reference_text": "", "expected_silence": True, "hypothesis": "noise"},
        {"reference_text": "", "expected_silence": True, "hypothesis": ""},
    ])
    assert report["cer"] == 0.0
    assert report["silence_false_positive_rate"] == 0.5


def test_manifest_requires_approved_consent(tmp_path: Path):
    manifest = tmp_path / "manifest.jsonl"
    manifest.write_text(json.dumps({
        "sample_id": "x", "audio_path": "x.wav", "language": "si",
        "reference_text": "x", "consent_status": "pending", "split": "held_out",
    }) + "\n")
    with pytest.raises(ValueError, match="consent_status"):
        _load_manifest(manifest)
