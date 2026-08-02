# Purawasi Project Memory

Last initialized: 2026-07-23; last updated: 2026-07-30 (Asia/Colombo)
Repository: `AGENTRIX26-TEAM25-Gmora`  
Current branch: `master`  
Current code baseline before this audit: `abbd064` (`docs(plan): record Sinhala fallback gate`)

This file is the durable working memory for the Purawasi transformation. It records what the code currently does, what the repository intends to do, and the constraints future changes must preserve. It is deliberately secret-free.

The active delivery source of truth is `TRANSFORMATION_PLAN.md`. Every completed vertical slice must update that plan's status and evidence before it is committed and pushed.

## Product identity

Purawasi (පුරවැසි, “citizen”) is a Sri Lankan government-services assistant. Its core promise is multilingual, voice-capable, plain-language guidance that helps a citizen understand a procedure, gather documents, identify eligibility and offices, track an application, and receive a personalized next step. The institutional side provides service-quality, feedback, bottleneck, enrichment, cost, latency, and model-drift intelligence.

Primary audiences are first-time applicants, rural/low-bandwidth users, elderly and low-literacy citizens, students, travelers, and small-business owners. Supported answer languages are English, Sinhala, Tamil, plus romanized Sinhala/Tamil detection paths (`singlish` and `tanglish`).

## Current architecture

```text
Web React/Vite/Tailwind       Mobile Expo/React Native
          \                    /
           FastAPI HTTP + SSE API
                    |
        identity / rate limit / telemetry middleware
                    |
        LangGraph-style async orchestrator
         decision: language + guardrail + router + CAG (parallel)
         main: recall + specialist retrieval/service + synthesis + verify
                    |
   Qdrant government KB / CAG / user memory
   PostgreSQL/Supabase or file-backed local JSON store
   Tavily web + public Reddit community retrieval (optional)
   OCR/document services, voice/STT/TTS, Redis/Arq, telemetry
```

The implementation is a pragmatic LangGraph-style orchestrator exposed as an async generator of SSE events. `GraphState` is the central in-turn contract. Heavy cloud dependencies are optional; the intended local mode remains useful with heuristic routing, seeded catalogs, lexical retrieval, hash embeddings, in-memory/file storage, and localized fallback answers.

## Repository map

- `src/api/`: FastAPI app, dependency-based identity, sessions, Pydantic schemas, and routers.
- `src/api/main.py`: app construction, lifespan initialization/seeding, CORS, rate limiting, request telemetry, router registration.
- `src/api/routers/`: health, chat, citizens, services, applications, documents, voice, memory, enrichment, analytics, scheduling, utilities, agents/MiroFish, admin, graph, and `/me` personalization endpoints.
- `/me` now also exposes owner-scoped Action Center task CRUD, checklist instantiation, completion/reopen lifecycle, and an aggregate next-actions payload; persistent deployments require the `citizen_tasks` and `task_events` schema objects.
- Reminder delivery now flows through `notification_outbox` with an idempotency key, status-guarded worker claims, bounded retry/backoff, and `dead` state; in-app notification rows carry the delivery key so worker retries cannot duplicate a reminder.
- Citizen notification preferences now persist locale, IANA timezone, quiet hours, per-channel consent, and channel enablement through owner-scoped `GET/PUT /me/notification-preferences`; outbox processing suppresses disabled/withdrawn channels and defers external delivery during quiet hours. Push is explicitly retained as disabled until a provider adapter is implemented.
- `analytics_events` now use a versioned envelope with source, user/session/request identity, occurrence time, and optional idempotency key; dashboard demand metrics count only service query/search events, and notification lifecycle events are durable facts. Demo mode is reported explicitly instead of being indistinguishable from live demand.
- Citizen memory now has an owner-scoped `/memory/preferences` consent switch; fact writes are normalized/deduplicated, carry source/session/confidence provenance, and are indexed with the same metadata for semantic recall. Disabled memory suppresses fact, episode, procedure, and vector recall while preserving the citizen's ability to re-enable it.
- KB retrieval now supports hybrid dense/sparse candidate pooling, language/source/service filters, district relaxation that preserves explicit filters, improved multilingual token scoring, duplicate suppression, official-source tie boosts, and citations carrying district/language. `scripts/evaluate_retrieval.py` validates held-out recall@k manifests without committing citizen data.
- `src/agents/`: language detection/translation, graded guardrails and injection fast filter, heuristic/LLM service router, state, orchestrator, verification, prompts, and `nodes/` for direct/knowledge/service agents.
- `src/services/chat_service/`: hybrid RAG, CAG cache, web research, Reddit/community retrieval, answer translation, community formatting, and chat titling.
- `src/services/checklist_service/`: service checklist generation, eligibility, missing-document checks, and community enrichment layering.
- `src/services/citizen_service/`: profiles, service-interest tracking, office routing, application lifecycle, and reminders.
- `src/services/document_service/`: OCR, extraction/classification, validation, and form guidance.
- `src/services/ingest_service/`: crawler, hybrid structural/semantic parent-child chunking, ingestion, seed logic.
- `src/services/analytics_service/`: telemetry aggregation, service-quality/feedback views, forecasts, and demo analytics seeding.
- `src/services/notification_service/`: in-app notifications and optional SMTP email.
- `src/services/servicepack_service/`: printable PDF/QR service packs.
- `src/memory/`: short-term turns, long-term facts, episodic summaries, procedural progress, recall and distillation.
- `src/infrastructure/`: typed settings, file/Postgres store abstraction, Qdrant wrapper, LLM providers, embeddings, telemetry/observability, TOON encoding, tasks, logging, security, and integrations.
- `src/voice/`: voice API adapters, LiveKit pipeline, STT, TTS, endpointing configuration, and agent process.
- `src/workers/`: Arq worker entry point for background jobs.
- `config/`: `services.yaml`, `districts.yaml`, `checklists.yaml`, `kb_seed.yaml`, `kb_sources.yaml`, `faqs.yaml`, `models.yaml`, and `params.yaml`.
- `sql/schema.sql`, `alembic/`: relational schema and baseline migration.
- `scripts/`: environment validation, local DB initialization, service seeding, KB scraping/ingestion, CAG rebuild, and Sinhala PocketSphinx fetch.
- `ui/`: the main working citizen web app; current shell is a unified chat surface with session sidebar, inline workflow blocks, voice hooks, KYC demo, notifications, low-bandwidth toggle, language switcher, and admin components.
- `mobile/`: Expo citizen chat with deep-link `purawasi://oauth/callback`, Keycloak AuthSession/WebBrowser flow, in-memory bearer session, and authenticated SSE chat path.
- `tests/`: 63 backend regression/evaluation tests across chat, auth, multilingual behavior, security, services, enrichment, memory consent/provenance, notifications, analytics truth, retrieval, Keycloak contracts, and STT evaluation.
- `SYSTEM_AUDIT_REPORT.md`: deep 2026-07-24 audit of the route surface, citizen/admin journeys, live dependencies, production blockers, and release gates.

## Request and answer lifecycle

1. `POST /chat` binds the request to a signed identity when available, otherwise accepts a guest continuity ID, ensures a session, and persists the user turn.
2. `run_chat_stream(GraphState)` runs language detection/translation, guardrail scope/injection classification, route resolution, and CAG lookup concurrently.
3. Verdicts are `smalltalk`, `out_of_scope`, `cache_hit`, or `proceed`. Smalltalk uses a direct response; out-of-scope/injection uses safe redirection/refusal; CAG returns the cached answer; `proceed` runs recall plus a specialist.
4. Specialist routing supports `knowledge_agent`, `service_agent`, `document_agent`, `direct_agent`, and optional MiroFish outside the normal chat graph. Multiple route nodes can fan out with `asyncio.gather`.
5. Knowledge retrieval uses official seeded/crawled KB content, optional Tavily web search when KB is weak, and optional public Reddit community results for experience-oriented or weak-KB queries. Official and community sources are explicitly tagged.
6. Service routing creates structured checklist, eligibility, journey, and office data. These are emitted as inline SSE `block` events (`checklist`, `journey`, `flow`, `office`, `schedule`) and rendered in the chat UI.
7. Synthesis streams answer tokens from Gemini first, then Groq/OpenRouter failover, then localized extractive/template fallback. Verification records grounded/not-grounded status and asks citizens to confirm changeable fees/procedures.
8. Before `done`, the API persists the assistant turn and session metadata. After delivery, memory distillation and telemetry run in background tasks.

Important SSE event types: `meta`, `stage`, `route`, `block`, `sources`, `token`, `done`, `error`. `done` includes answer, verdict, route label, and stage timings.

## Data and persistence

Relational tables in `sql/schema.sql` cover `chat_sessions`, `st_turns`, `mem_facts`, `mem_episodes`, `mem_procedures`, `citizens`, `user_profiles`, services, districts, offices, applications, enrichment queue, notifications, feedback, service interests/reminders, analytics events, documents, sensitive mappings, turn metrics, and error logs.

Storage modes:

- With `DATABASE_URL`, `PostgresStore` uses SQLAlchemy/asyncpg with TLS verification, retrying transient operations and refusing silent split-brain fallback.
- Without it, `FileStore` persists local rows to `data/local_store.json` atomically. `LOCAL_STORE_PATH` can relocate it; an empty override can force pure in-memory behavior.
- Qdrant is used when configured. Without it, the local wrapper keeps vectors in process and provides lexical fallback.
- Embeddings use Gemini for the KB when configured and local sentence-transformers for memory; deterministic hash vectors are the final fallback.

Memory tiers:

- Short-term: recent `st_turns` ring (20 by default).
- Long-term: durable facts in `mem_facts` plus user-memory vector index.
- Episodic: compact summaries in `mem_episodes` after conversation growth.
- Procedural: active service step/state in `mem_procedures`.

PII is masked before embedding; original-to-masked mappings belong only in the separate encrypted relational store. Never place real secrets or raw sensitive mappings in this file, config catalogs, logs, vectors, or committed fixtures.

## Security model

- Guest/citizen identity: HMAC-signed compact user token (`typ=user`, subject, role, expiry). A raw `X-User-Id` is continuity only and never grants a privileged role.
- Admin identity: separate HMAC-signed admin token from env-seeded username plus PBKDF2 or legacy SHA-256 password hash. All `/admin/*` data routes require `require_admin`.
- Keycloak/OIDC compatibility seam: when `KEYCLOAK_URL` is configured, bearer tokens are verified against cached JWKS with issuer, audience, expiry, issued-at, subject, and RS256 checks; Keycloak realm/client roles map to the local `citizen`, `analyst`, `officer`, and `admin` policy vocabulary. Legacy HMAC validation remains an explicit migration fallback.
- Web and mobile clients now use public Keycloak Authorization Code + PKCE clients (`purawasi-web` and `purawasi-mobile`); browser tokens stay in session storage, mobile tokens stay in memory, and all citizen API modules prefer the verified OIDC access token while guest fallback remains available.
- Sinhala STT now rejects a non-empty fine-tuned/PocketSphinx candidate when its safety score is below threshold and tries the configured fallback engine first; model accuracy remains unclaimed until the consented held-out audio benchmark is populated.
- Aggregate admin analytics accepts verified Keycloak `analyst`, `officer`, and `admin` roles through `require_analytics_access`; enrichment mutation and observability admin routes remain narrower until the full staff-scope migration.
- The web admin client deliberately selects a Keycloak staff token or `/admin/login` token and never lets a citizen guest token shadow it; this is covered by the live browser demo checkpoint.
- Production startup rejects placeholder JWT secret, PII salt, missing encryption key, or missing admin password hash.
- Expensive POST paths (`/chat`, `/voice/ask`, `/documents/upload`) are rate limited per IP.
- SQL table/column identifiers are allowlisted before interpolation.
- Session ownership is checked on turn reads; tests cover IDOR blocking and role-header spoof prevention.
- Production gaps still requiring attention: real KYC/digital identity, guest-to-Keycloak identity linking, admin Keycloak migration, key rotation, CSRF strategy for browser auth, audit trails, multi-admin/officer scoping, upload malware/content limits, deployment-grade secret management, and a reachable/verified PostgreSQL connection.

## Configuration and integrations

Typed settings are in `src/infrastructure/config.py` and load `.env`. Main optional integrations are Gemini, AgentRouter, Groq, OpenRouter, Qdrant, Postgres/Supabase, Langfuse, Tavily, LiveKit, Deepgram, local Whisper/PocketSphinx, Redis, SMTP, and MiroFish. AgentRouter uses the OpenAI-compatible `https://co.agentrouter.org/v1` endpoint when explicitly selected through `LLM_PRIMARY_PROVIDER=agentrouter`; Gemini remains the default until a controlled comparison supports switching.

Keycloak settings are `KEYCLOAK_URL`, `KEYCLOAK_REALM`, `KEYCLOAK_CLIENT_ID`, `KEYCLOAK_AUDIENCE`, optional `KEYCLOAK_JWKS_URL`, and `ALLOW_LEGACY_AUTH`. Local Compose provisions a pinned Keycloak 26.7.0 container with PostgreSQL persistence and the secret-free realm export at `infra/keycloak/realm-purawasi.json`; browser/mobile PKCE token lifecycle, identity-link migration, and end-to-end provider tests remain planned work.

Canonical local commands:

```bash
make install
make api
make web
make test
make lint
make seed
make scrape
make ingest
make migrate
```

Use `./.venv/bin/python` when the shell does not expose the project interpreter. The current environment has a populated `.venv`; the system `python` command is absent. The UI has installed dependencies and builds with `npm run build`.

## Current verification baseline (2026-07-24)

- Web production build: PASS (`tsc -b && vite build`). There is one non-blocking Vite warning because `ui/src/lib/api.ts` is both statically and dynamically imported.
- Ruff: PASS from the project virtualenv (`./.venv/bin/python -m ruff check src scripts tests`). System `ruff` is not installed.
- Focused backend slice: PASS, 17/17 tests (`test_auth.py`, `test_services.py`, `test_enrichment_memory.py`).
- Full collection: 63 tests passed in 26.39 seconds.
- A system-Python run fails immediately because `loguru` is unavailable outside `.venv`; this is an environment invocation issue, not a declared dependency gap.
- There is a pytest-asyncio deprecation warning because `asyncio_default_fixture_loop_scope` is not explicitly configured.
- There is a Python deprecation warning for `datetime.utcnow()` in `src/services/ingest_service/pipeline.py`.
- `./.venv/bin/python scripts/validate_env.py --live`: Gemini, Qdrant (7 collections), SMTP, and MiniLM probes passed; PostgreSQL failed from this environment.
- Local Keycloak 26.7.0 discovery/JWKS passed; disposable web PKCE login, token exchange, API OIDC verification, and cleanup passed. The interactive flow verified `aud=purawasi-api` and mapped the user to `citizen`.
- Live API readiness is currently 503 because the configured PostgreSQL path reports network/certificate failures. Do not treat the external database as available until both psycopg and asyncpg probes pass.
- `npm run lint` remains blocked because `eslint` is not installed in `ui`; web build and mobile typecheck/Expo export pass.
- Browser validation is shell-level only; no automated browser/mobile E2E suite exists yet. The mobile app remains chat/auth-only, and standalone web `ServicesPanel`/`DocumentsPanel` components are not mounted.

## Known product gaps and transformation priorities

1. Make the full backend suite deterministic and terminating; isolate SSE/background-task lifecycle and add explicit async cleanup.
2. Establish real end-to-end environment validation: dependency bootstrap, health/readiness semantics, migrations, Qdrant/Postgres startup, and repeatable seed/ingestion commands.
3. Replace demo KYC and local browser-only identity with a production-grade identity/session model while preserving guest access.
4. Make voice truly first-class in the chat composer across browser fallback and LiveKit, with observable Sinhala/Tamil STT/TTS quality and endpointing metrics.
5. Upgrade memory from heuristics to consent-aware, deduplicated, editable, expirable facts with explicit user controls and reliable ST→LT consolidation.
6. Harden retrieval freshness and provenance: scheduled crawling, source validity/recency, citations, parent expansion, district-aware filtering, and official/community answer separation.
7. Separate admin UI/runtime concerns fully and expand operational dashboards with auth audit, error traces, cost by provider, p50/p95, drift, and data-quality signals.
8. Add accessibility, mobile, low-bandwidth, upload limits, observability, and security integration tests; honor reduced motion and screen-reader semantics.
9. Add CI/CD only after local determinism is achieved: lint, typecheck, unit/integration/e2e, migration checks, dependency/security scan, and preview deployment.
10. Treat every government fee, deadline, eligibility rule, and office detail as time-sensitive; answer with source age and a confirmation path.

## Design decisions to preserve

- One citizen chat surface with intent-driven inline workflows, not disconnected feature silos.
- Parallel decision graph and parallel compound specialist routes to protect latency.
- Official government evidence is primary; community advice is supplemental and visibly labeled.
- Local degraded mode must remain usable without cloud keys.
- Never trust role headers or client-supplied identity for authorization.
- Do not persist raw PII in embeddings or logs.
- Prefer structured data blocks for checklists/journeys/offices over dumping markup into prose.
- Keep pricing/model assignments in `config/models.yaml`, tunables in `config/params.yaml`, and runtime secrets only in `.env`.
- Do not edit the baseline Alembic revision for future schema changes; add a new revision.
- Add messaging channels through provider-neutral adapters around the existing orchestrator, tasks, memory, outbox, and analytics; do not create separate bot intelligence or data stores.
- Deliver Telegram as the first live omnichannel slice, then WhatsApp Cloud API sandbox/production onboarding, with explicit identity linking and consent.

## Immediate next move

Use `SYSTEM_AUDIT_REPORT.md` as the current release gate. For the pitch expansion, implement the provider-neutral channel foundation and a complete Telegram citizen journey before adding the WhatsApp Cloud API sandbox. Preserve the PostgreSQL/Qdrant/FastAPI core, complete browser/mobile E2E, and populate the real Sinhala/retrieval held-out benchmarks. Do not claim production readiness from local or provider-sandbox tests alone.

## Prototype hardening checkpoint — 2026-07-24

The local pitch stack is now self-contained and live-validated: PostgreSQL 16, Qdrant, Redis, and Keycloak Compose services are healthy; Alembic migrates the schema; API and worker images build with a CPU-only Torch constraint; and `/health/ready` returns 200. The stock Postgres path deliberately does not require pgvector because Qdrant is the prototype vector backend.

The connected demo journey is: guest session → chat/service checklist → instantiate citizen tasks → action center → complete task, with admin analytics filters and CSV export. Web mounts Services and Documents; mobile now exposes Chat, Services, and My Actions. Keycloak is the preferred staff/citizen verifier, guest history can be linked to a verified subject, and the legacy admin token remains only as a demo/migration fallback.

Verification at this checkpoint: 65 backend tests, Ruff, web build, mobile TypeScript, Compose config, API/worker image builds, live Compose readiness, Keycloak discovery, Qdrant health, checklist/task flow, filtered analytics, and CSV export passed. Email-provider failure is covered by a regression test and remains retryable rather than delivered.

Do not describe this as production-complete. For the competition pitch, call it a reliable prototype/demo mode. The remaining honest boundaries are held-out Sinhala STT quality measurement, browser/native interactive E2E, real SMTP/push acceptance, official government application APIs, durable multi-instance observability/retention governance, and disabling legacy staff auth after Keycloak users/roles are provisioned.

Next highest-value work after the pitch: add Playwright plus mobile smoke automation, provision disposable Keycloak citizen/officer users for interactive PKCE tests, populate the consented Sinhala benchmark, and publish retrieval/STT quality numbers rather than qualitative claims.

## WhatsApp Cloud API prototype checkpoint — 2026-07-29

Commit `f1653ea` adds the first real WhatsApp Cloud API adapter. Meta webhook
challenge verification and `X-Hub-Signature-256` validation are fail-closed;
inbound messages/status callbacks are normalized; Redis-backed provider-message
deduplication prevents replayed callbacks across instances; and a local fallback
exists only for a single-process demo when Redis is unavailable.

WhatsApp text messages now enter the existing orchestrator with a stable
pseudonymous channel user/session, persist into the same turn store, and emit
durable channel analytics. Outbound text uses the configured Graph API version
and marks only provider acceptance, while delivery/read status remains a separate
event. `/health` exposes boolean WhatsApp client/webhook readiness signals.

The adapter is intentionally not represented as production-complete: no real Meta
credentials are committed, and live test-number delivery, Keycloak channel linking,
consent/preferences, templates/media, durable outbox integration, and browser/mobile
E2E still require the next implementation slices. The verified local baseline after
this change is 70 backend tests plus Ruff.

## Pitch survey evidence checkpoint — 2026-07-30

The team-provided Google Forms export was analyzed into the secret-free
`PITCH_SURVEY_INSIGHTS.md`. It contains 105 responses and is explicitly treated
as a self-selected, youth-heavy directional sample: 78 respondents (74.3%) are
18–24. The strongest defensible findings are 84.8% reporting long waiting times,
60.0% complex processes, 59.0% unclear requirements, 77.9% selecting at least 31
minutes at an office, and 49.0% selecting at least one hour. Integrated-platform
usefulness averaged 4.20/5 (76.7% selecting 4 or 5), while likelihood of using an
official AI-assisted platform averaged 4.21/5 (80.0% selecting 4 or 5).

The office-time midpoint estimate of approximately 70 minutes is not an observed
mean and must not be pitched as a national average. These survey results support
the prototype narrative and demo priorities, but do not prove national demand,
accuracy, time savings, government adoption, or willingness to pay.

## Service tracks and visit-timing checkpoint — 2026-07-30

Branch `feature/citizen-service-tracker` adds three capabilities the product
previously lacked, across Alembic revisions `0003`–`0006` (all additive).

**Visit timing.** No national dataset of Sri Lankan government-office wait times
exists, so `config/service_operations.yaml` seeds a synthetic planning prior and
`config/sl_calendar.yaml` seeds the working calendar. Citizen reports through
`POST /services/visit-report` blend into a posterior that promotes a row from
`synthetic_prior` to `community_observed` once it clears the threshold.

Provenance rules that must never be relaxed:

- Timing values never enter a chat answer's `sources`; they are planning
  guidance, not evidence, and must never be cited as a government source.
- The synthesis context key is `visit_timing_estimate_not_official`, and the
  prompt requires hedged wording ("usually quieter", "aim to arrive by").
- `sl_calendar.yaml` is `verified: false` until reconciled against the official
  holiday gazette; while false, closures are reported as "Likely closed".
- Citizen-facing labels read "Planning estimate — not measured data" until real
  reports exist, then "Based on N citizen reports".
- Published official data is never overwritten by citizen reports, and a seeded
  re-run never downgrades an observed row.

**Task hierarchy.** `citizen_tasks` nests exactly two levels: a `service_track`
owns `document` and `step` children. Completing a track cascades to children;
completing the last child never auto-closes the track, only reports
`ready_to_complete`. `config/service_prerequisites.yaml` maps checklist items to
the service that issues them, so "I don't have this" spawns a nested track;
depth is capped at 2 with cycle detection because the real dependency graph is
cyclic (passport needs NIC; a lost NIC can need a passport).

**Reminders.** `citizen_tasks.due_at` is finally read. Five rules in
`src/services/notification_service/rules.py` feed the existing outbox, each with
a stable idempotency key so the worker can repeat safely. The per-minute
reminder scan is now bounded.

**Follow-ups.** `src/agents/followup.py` is a deterministic registry, not LLM
generation. One dismissible question per turn; never on smalltalk, out-of-scope,
cache hits, or injection; never re-asked. Durable slots persist to `mem_facts`
only with memory consent; errand-scoped slots stay in `chat_sessions.meta`.

**UI.** "My Services" replaces the Action Center. A persistent mobile bottom nav
fixes a real bug: the surface switcher was `lg:flex` only with its fallback
inside the non-chat branch, so on a phone there was no path from Chat to
Services or Documents. `ui/tests/responsive.spec.ts` now gates layout at
360/390/768/1024/1440 in CI.

Verified locally: 263 backend tests (1 pre-existing failure from the uninstalled
optional `langchain_openai`), Ruff, `tsc -b`, `vite build`, and 45 Playwright
checks. Not verified: no live PostgreSQL/Qdrant/Redis/worker in this
environment, so migrations and cron entries are reviewed but unexecuted; holiday
dates unconfirmed; every operations row is still a seeded prior.
