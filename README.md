# Purawasi

> **Purawasi** (පුරවැසි — "citizen") is a production-grade, multilingual,
> voice-first multi-agent AI platform for government and citizen services.
> It empowers citizens to navigate complex government workflows with intelligent
> step-by-step guidance, document management, form completion, real-time
> eligibility verification, and community-powered checklists.

## Overview

Purawasi is built for Sri Lanka and supports Sinhala, Tamil, and English across
text, voice, and mobile channels. The platform delivers a robust multi-agent
orchestration architecture, advanced voice and language intelligence,
community-enrichment workflows, and strong privacy/security controls.

### What it does

- Multilingual interaction: Sinhala / Tamil / English with Singlish romanized
  script detection and native-script response.
- Voice-first UX: sub-2s latency voice paths, Whisper STT fallback, and edge TTS.
- Complex workflow orchestration: multi-agent supervisor execution, parallel
  reasoning, and merge/verification for safe, coherent output.
- Document workflows: OCR, form auto-fill, validation, blur detection, and
  guided field assistance.
- Community-powered intelligence: capture and verify crowd-sourced checklists,
  then promote trusted items into the official knowledge base with clear
  labeling.
- Privacy and security: PII detection/masking, encrypted storage, RBAC, and
  prompt-injection hardening.

## Architecture

### Decision Graph (parallel pre-flight)

- Guardrail Agent: scope checking and jailbreak defense
- Router/Service-Resolution Agent: route classification and compound query detection
- CAG Context-Aware Lookup: FAQ cache and context-aware retrieval
- Language Agent: Singlish romanized-script detection for multilingual understanding

### Main Supervisor Graph (fan-out / fan-in)

The supervisor dispatches five specialized agent nodes concurrently using Belsyncio.gather:

- Knowledge Agent
  - Retrieval and policy evidence
  - Web research and community Q&A
  - Government KB RAG + Tavily verification + Reddit API
- Service Agent
  - Eligibility checking
  - Checklist generation
  - Office routing and journey simulation
  - Missing-document detection
- Document Agent
  - Tesseract OCR
  - Form field auto-fill
  - Document validation and blur detection
  - Intelligent field guidance
- Profile Agent
  - Memory recall
  - Citizen profile context
  - Application status tracking
- Direct Agent
  - Greetings and small talk
  - Web-sourced quick answers
  - No-tool paths for fast responses

### Merge & Verification

- Synthesizes parallel agent outputs into a coherent, language-correct final answer
- Applies cross-checks to reduce hallucinations
- Ensures consistency across Sinhala, Tamil, and English responses

## Voice & Language Intelligence

- Singlish detection and translation for retrieval while responding in native script
- Multilingual E5 embedding space for cross-lingual memory continuity
- Whisper STT fallback for Sinhala/Tamil coverage
- Edge TTS native multilingual speech synthesis
- Tuned voice activity detection (VAD)
- 600ms end-of-utterance endpointing for responsive natural pauses

## Community Enrichment Loop

- Post-visit checklist capture flow
- Verified community-reported items with district-aware and service-specific tagging
- Threshold-based promotion to the official knowledge base
- Transparent source labeling: Official vs Community-reported

## Security & Privacy

- Presidio PII detection and masking before embedding
- Encrypted vector storage
- Role-based access control (RBAC)
- Separate sensitive mapping store
- Prompt-injection hardening

## User Experience

- Single chat surface with auto-detected intent:
  - info / checklist / office-routing / document-upload / service-status / smalltalk
- Inline rich blocks: service checklists, journey timelines, office routing, OCR reports,
  tables, and FAQs
- Sessions sidebar with auto-titling and persistence
- Integrated mic and attachment composers
- Route badges and per-stage latency visualization

## Rural Access Optimization

- Automatic low-bandwidth mode detection using Network Information API + latency probing
- TOON token-oriented serialization for inter-agent payloads
- Hybrid chunking (structural + semantic)
- Hybrid retrieval with dense + BM25 sparse search
- Printable service packs with PDF + QR codes
- Responsive mobile-first design with ≥44px touch targets

## Tech Stack

- Python · FastAPI · LangGraph multi-agent orchestrator
- Gemini 2.5 Flash · Llama 3.3 70B (Groq + OpenRouter failover)
- Qdrant dual vector stores: government KB + user memory
- PostgreSQL / Supabase
- React · Vite · TypeScript · Tailwind
- React Native
- Tesseract OCR
- LiveKit · Whisper STT · edge-tts
- Redis / Arq workers
- Langfuse observability
- PRAW (Reddit API)
- MiroFish agent coordination

## Quick start (local)

`Baash
# 1. Backend deps
uv venv && source .venv/bin/activate
uv pip install -r requirements.txt

# 2. Configure secrets
cp .env.example .env   # then fill in keys (see SETUP_GUIDE.md)

# 3. Run the API
make api               # → http://localhost:8000  (docs at /docs, health at /health)

# 4. Frontend
cd ui && npm install && npm run dev   # → http://localhost:5173
`

Everything runs in a degraded local mode without cloud keys using in-memory
vector and relational stores plus stubbed embeddings so you can experiment
before provisioning external services.

## Repository layout

`
src/        FastAPI app, LangGraph agents, MCP servers, services, voice, workers, infrastructure
ui/         React web (Vite + TS + Tailwind, Soft UI)
mobile/     React Native app
sql/        Schema and seed data
scripts/    Ingestion, scraping, and seeding scripts
config/     YAML models, params, services, FAQs
docker/     Dockerfiles and docker-compose for local development
`

## Documentation

- [plan.md](./plan.md) — full product and engineering plan
- [SETUP_GUIDE.md](./SETUP_GUIDE.md) — provisioning keys and services
