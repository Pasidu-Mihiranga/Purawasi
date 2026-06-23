# Purawasi

> **Purawasi** (පුරවැසි — "citizen") is an agentic AI platform for Sri Lankan
> government & citizen services. It is multilingual (Sinhala / Tamil / English),
> voice-first, and built on a LangGraph multi-agent core that helps citizens
> understand procedures, gather documents, complete forms, and get personalized
> step-by-step guidance — while giving institutions actionable process intelligence.

See [`plan.md`](./plan.md) for the full product & engineering plan.

## Architecture at a glance

```
Citizen (Voice / Text · Si / Ta / En)
  → React Web / React Native (Soft UI, i18n, low-bandwidth mode)
    → FastAPI (auth · sessions · SSE · RBAC · uploads)
      → LangGraph orchestrator
          ├─ Decision graph (Guardrail ∥ Router ∥ CAG ∥ Language)
          └─ Main graph (recall → supervisor → fan-out agents → merge → save_memory)
              ↳ Dual retrieval: Government KB (Gemini emb, Qdrant) + User Memory (e5-base) + Tavily
```

## Tech stack

FastAPI · LangGraph · Gemini 2.5 Flash · Llama 3.3 70B (Groq, OpenRouter failover) ·
Qdrant · Supabase/PostgreSQL · Langfuse · Tavily · LiveKit + Whisper STT + edge-tts ·
Tesseract OCR · Redis/Arq · React + Vite + Tailwind (Neumorphic Soft UI) · React Native.

## Quick start (local)

```bash
# 1. Backend deps
uv venv && source .venv/bin/activate
uv pip install -r requirements.txt

# 2. Configure secrets
cp .env.example .env   # then fill in keys (see SETUP_GUIDE.md)

# 3. Run the API
make api               # → http://localhost:8000  (docs at /docs, health at /health)

# 4. Frontend
cd ui && npm install && npm run dev   # → http://localhost:5173
```

Everything runs **without any cloud keys** in a degraded local mode (in-memory
vector + relational stores, hash-stub embeddings) so you can explore the flows
before provisioning accounts. Add keys to unlock real retrieval, voice, etc.

## Repository layout

```
src/        FastAPI app, LangGraph agents, MCP servers, services, voice, workers, infrastructure
ui/         React web (Vite + TS + Tailwind, Soft UI)
mobile/     React Native app
sql/        Schema + seed data
scripts/    Ingestion / scraping / seeding scripts
config/     models / params / services / faqs YAML
docker/     Dockerfiles + docker-compose (local dev)
```

## Documentation

- [`plan.md`](./plan.md) — full plan (architecture, agents, phases)
- [`SETUP_GUIDE.md`](./SETUP_GUIDE.md) — provisioning keys & services
