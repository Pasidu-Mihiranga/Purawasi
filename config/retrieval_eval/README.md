# Retrieval evaluation manifest

Use this manifest for approved, non-personal multilingual query benchmarks. Do
not add citizen conversations, NICs, phone numbers, or raw uploaded documents.

Each JSONL row requires:

- `query`: Sinhala, Tamil, English, or mixed-language query.
- `expected_service`: canonical service label expected in the top-k results.

Optional filters are `service`, `district`, `source`, `language`, and an
evaluation-only `sample_id`. The runner reports recall@k and the retrieved
service labels. Keep held-out queries separate from ingestion fixtures.

Run manifest validation with:

```bash
python scripts/evaluate_retrieval.py config/retrieval_eval/manifest.example.jsonl --dry-run
```
