# Sinhala STT evaluation corpus

Audio is intentionally kept outside Git. Use `manifest.example.jsonl` as the
schema template and create a private manifest with:

- `sample_id`, `audio_path`, `language`, `reference_text`, and `split`;
- `consent_status: approved` and an anonymized `speaker_hash`;
- `audio_sha256` for fixture integrity;
- `expected_silence: true` for silence/music/background-only clips;
- optional `expected_intent` for a separately evaluated intent classifier.

Run a safe manifest check without loading a model:

```bash
./.venv/bin/python scripts/evaluate_stt.py \
  config/stt_eval/manifest.example.jsonl --dry-run
```

For a private held-out corpus, point `audio_path` at the external corpus and
replace the placeholder hashes with the fixed files' hashes. The report includes
CER, normalized WER, silence false-positive rate, rejection/confirmation rates,
engine/model versions, and per-sample latency. Do not commit audio, raw personal
transcripts, names, phone numbers, NICs, or unreviewed consent records.
