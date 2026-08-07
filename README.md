# Purawasi

> **Purawasi** (පුරවැසි — "citizen") is an agentic AI platform for Sri Lankan
> government & citizen services. It is multilingual (Sinhala / Tamil / English),
> voice-first, and built on a LangGraph multi-agent core that helps citizens
> understand procedures, gather documents, complete forms, and get personalized
> step-by-step guidance — while giving institutions actionable process intelligence.

See [`plan.md`](./plan.md) for the full product & engineering plan.

<p align="center">
  <img src="ScreenShots/DekstopUi.jpeg" alt="Purawasi desktop chat UI" width="90%">
</p>

## How it works

A LangGraph state machine routes every citizen message through parallel specialist
agents — understanding intent and language, retrieving from official sources,
verifying dates and conflicts, planning dependencies, and monitoring for changes
and reminders — before returning a cited, actionable plan.

<p align="center">
  <img src="ScreenShots/Simple architechture of how agents works.png" alt="Agent architecture: citizen goal in, LangGraph specialists, cited plan out" width="80%">
</p>

```
Citizen (Voice / Text · Si / Ta / En)
  → React Web / React Native (Soft UI, i18n, low-bandwidth mode)
    → FastAPI (auth · sessions · SSE · RBAC · uploads)
      → LangGraph orchestrator
          ├─ Decision graph (Guardrail ∥ Router ∥ CAG ∥ Language)
          └─ Main graph (recall → supervisor → fan-out agents → merge → save_memory)
              ↳ Dual retrieval: Government KB (Gemini emb, Qdrant) + User Memory (e5-base) + Tavily
```

## Why it exists

We surveyed citizens and cross-checked against government-side sources before
building anything. The pattern was consistent: a small number of people absorb
most of the wasted time, and it adds up to real working time lost every year.

<p align="center">
  <img src="ScreenShots/Research done from people in sri lanka.png" alt="Citizen survey: hours lost to government services, per 1,000 people" width="49%">
  <img src="ScreenShots/Research done from government side.png" alt="Citizen survey: hours lost to government services, raw sample" width="49%">
</p>

## Features

### 🗣️ Multilingual, voice-first chat
Sinhala, Tamil, and English throughout — chat, voice, and a whole-page translate
toggle. Sinhala/Tamil STT runs on a fine-tuned Sinhala Whisper (GPU fp16 when
available), correction is anchored with a gov-service term glossary and an LLM
cleanup pass, and a confidence-aware safety contract gates low-quality candidates
before they reach the citizen. TTS replies in a natural-speed, configurable voice.

### 📋 Document & procedure guidance
Ask in plain language and get a step-by-step, cited process map — required
documents, the office to visit, and the next correct action — generated from
official sources instead of guesswork.

### ✅ Checklists & nested service tracks
Document prerequisites expand into nested service tracks, and citizen checklists
are grouped so related requirements (e.g. NIC → Birth Certificate → Marriage
Certificate) surface together instead of as one flat list.

### 🧭 My Services & Action Center
A grouped "My Services" surface replaces a flat action list, giving citizens one
place to track every open task, required document, and scheduled visit across
services.

### 📅 Event & visit planning
Citizens can schedule an office visit directly from a conversation ("Tomorrow",
"In 3 days", "In 1 week"). The assistant advises *when* to visit based on real
operating calendars and a working prior for demand, seeded from real service
operations data.

### ⏰ Reminders
Citizens are reminded about due tasks, missing documents, and upcoming visits,
with an idempotent delivery outbox so reminders are never dropped or duplicated,
plus a preference policy so citizens control what they hear from and when.

### 🤖 Telegram bot
The full assistant — service search, checklist, nearby offices, reminders, and
voice support — is available natively in Telegram, using the same orchestrator,
sessions, and analytics pipeline as the web app.

<p align="center">
  <img src="ScreenShots/TelegramBot.png" alt="Purawasi Telegram bot: language selection and main menu" width="30%">
</p>

A WhatsApp Cloud API text journey is also included as a prototype channel on the
same infrastructure.

### 🧠 CAG (Cache-Augmented Generation)
Frequent, stable government-service questions are answered from a fast cached
knowledge layer instead of a full retrieval round-trip, cut in ahead of the
heavier RAG path for latency and cost.

### 🎯 Personalized memory
With citizen consent, Purawasi remembers relevant context across conversations —
so returning citizens don't have to re-explain their situation — with a
relevance floor that falls back to web/community search rather than forcing an
answer from stale or off-topic memory.

### 🪪 For You: personalization & KYC
A personalized "For You" feed suggests relevant services and news based on the
citizen's profile, unlocked through a lightweight KYC sign-in (with full
Keycloak OIDC/PKCE for both web and mobile).

### 📶 Low-network mode
Purawasi is built for Sri Lanka's real connectivity conditions: an auto-detecting
low-bandwidth mode trims payloads and degrades gracefully so the assistant stays
usable on a slow or unstable connection, on both mobile and desktop.

<p align="center">
  <img src="ScreenShots/Mobile Ui.png" alt="Purawasi mobile UI: office listings, visit scheduling, checklist" width="35%">
</p>

### 💬 Feedback & service-quality system
Citizens can rate services and report visit outcomes; that signal feeds directly
into the admin panel's Feedback Insights and Service Quality boards, and into the
visit-timing model, so the system gets more accurate as more citizens use it.

### 📊 Admin panel: live observability & MiroFish predictions
A full operations dashboard for institutions: live turn/latency/cost metrics,
per-stage latency, route mix, cost-by-model breakdown, and recent errors —
alongside **MiroFish-powered demand forecasting** for capacity planning, and
visit-timing intelligence built from real citizen visit reports rather than
synthetic priors alone.

<p align="center">
  <img src="ScreenShots/AdminPanel.png" alt="Purawasi admin panel: live observability, latency, cost, route mix" width="90%">
</p>
<p align="center">
  <img src="ScreenShots/AdminPanel2.png" alt="Purawasi admin panel: MiroFish demand forecast and visit timing intelligence" width="90%">
</p>

### 🔐 Security & access control
Signed session tokens (not header-trusted identity), Keycloak-authorized staff
roles for admin/analytics, salted PBKDF2 admin passwords with throttled login,
per-IP rate limiting on LLM/OCR endpoints, and citizen-ownership enforcement
across every action.

## Tech stack

FastAPI · LangGraph · Gemini 2.5 Flash · Llama 3.3 70B (Groq, OpenRouter failover) ·
Qdrant · Supabase/PostgreSQL · Langfuse · Tavily · MiroFish · LiveKit + Whisper STT + edge-tts ·
Tesseract OCR · Redis/Arq · Keycloak/OIDC · React + Vite + Tailwind (Neumorphic Soft UI) · React Native.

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

### Sign-in

Chat works with no account at all, like ChatGPT: the first message mints an
anonymous guest plus a signed session token that only that browser holds. Those
conversations are private — a `user_id` on its own (in a header or a request
body) identifies nobody, so one signed-out visitor can never open another's
history. Signing in later moves the anonymous history onto the verified account;
signing out leaves the device as a fresh anonymous visitor.

The **Sign in** button uses Keycloak, so start it before trying it locally:

```bash
docker compose up -d keycloak     # → http://localhost:8081
```

It imports the `purawasi` realm (Authorization Code + PKCE, no client secrets)
and seeds one **local-only** citizen — `demo.citizen` / `demo-local-only` — so the
flow is usable immediately. The realm sets `sslRequired: none` and allows
`localhost` redirect URIs because it is served over plain HTTP; never import it
into a shared environment, and set `KEYCLOAK_ADMIN_PASSWORD` in `.env` rather
than reusing the example bootstrap password.

If Keycloak is unreachable the UI says so and offers the demo KYC sign-in
instead of redirecting to a dead page. Deployed builds must pass their own
`VITE_KEYCLOAK_URL` (a Docker build arg on the `web` image) — unset, browsers are
told no OIDC provider is published rather than being sent to `localhost:8081`.

Everything runs **without any cloud keys** in a degraded local mode (in-memory
vector + relational stores, hash-stub embeddings) so you can explore the flows
before provisioning accounts. Add keys to unlock real retrieval, voice, etc.

### WhatsApp Cloud API prototype

The API includes a provider-signed WhatsApp Cloud API text journey:

- `GET /webhooks/whatsapp` handles Meta's subscription challenge.
- `POST /webhooks/whatsapp` verifies `X-Hub-Signature-256`, deduplicates callbacks
  through Redis when available, and asynchronously uses the existing assistant,
  session memory, and analytics pipeline.
- Outbound replies use the Graph API and are recorded as provider-accepted until
  a later delivery/read status callback confirms the final state.

To activate it, create a Meta developer app with a WhatsApp Business test number,
then place these values only in the runtime `.env` or VPS secret store (never Git):
`WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_BUSINESS_ACCOUNT_ID`,
`WHATSAPP_APP_SECRET`, `WHATSAPP_VERIFY_TOKEN`, and the API version shown by Meta.
Configure the callback URL as `https://YOUR_DOMAIN/webhooks/whatsapp`, subscribe
the app to the `messages` field, and use the same verify token in Meta and the
runtime environment. For GitHub Actions/VPS automation, add each value as a
repository/environment secret with the matching `WHATSAPP_*` name; secret values
are intentionally not stored in this repository.

The Meta test number and a publicly reachable HTTPS callback are still required
for live validation; local contract tests do not claim that Meta delivery has
been validated.

### Telegram Bot API prototype

The Telegram text journey uses the same orchestrator, sessions, memory, and
analytics path as web chat:

- `POST /webhooks/telegram` verifies `X-Telegram-Bot-Api-Secret-Token`, deduplicates
  updates through Redis when available, acknowledges quickly, and processes the
  answer asynchronously.
- Text replies are chunked to Telegram's message limit and provider-accepted
  message IDs are recorded in analytics.
- Voice and document updates are safely classified as unsupported until their
  consented STT/document flows are enabled; they are not silently treated as text.

For a VPS deployment, put `TELEGRAM_BOT_TOKEN`, `TELEGRAM_WEBHOOK_SECRET`, and
`TELEGRAM_WEBHOOK_URL=https://YOUR_DOMAIN` in the runtime secret store. Register
the HTTPS webhook from the VPS shell without putting the token in Git:

```bash
curl -fsS "https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/setWebhook" \
  --data-urlencode "url=${TELEGRAM_WEBHOOK_URL}/webhooks/telegram" \
  --data-urlencode "secret_token=${TELEGRAM_WEBHOOK_SECRET}"
```

Then verify `GET /health` reports `telegram_webhook: true`. The production
callback must use HTTPS, Redis should be shared by API instances, and the bot
token must remain only in the VPS/GitHub environment secret store.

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

- [`TRANSFORMATION_PLAN.md`](./TRANSFORMATION_PLAN.md) — active, test-gated delivery roadmap and progress tracker
- [`PROJECT_MEMORY.md`](./PROJECT_MEMORY.md) — durable architecture, constraints, and verified project baseline
- [`plan.md`](./plan.md) — full plan (architecture, agents, phases)
- [`SETUP_GUIDE.md`](./SETUP_GUIDE.md) — provisioning keys & services
