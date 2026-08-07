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
