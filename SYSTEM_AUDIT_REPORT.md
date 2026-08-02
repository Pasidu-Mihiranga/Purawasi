# Purawasi System Audit Report

Audit date: 2026-07-24
Repository: `AGENTRIX26-TEAM25-Gmora`
Branch audited: `master`
Audit type: architecture, product-surface, security, reliability, live dependency, and journey validation

## Executive verdict

Purawasi is a substantial working prototype with a real FastAPI backend, LangGraph-style agent pipeline, Qdrant retrieval, PostgreSQL schema, Redis/Arq worker, React web client, Expo mobile client, Keycloak realm, citizen action center, notification outbox, consented memory, and admin analytics.

The core citizen web experience is connected and usable in a hermetic/local environment. It is not yet production-ready or fully aligned with the intended “all features working” design because:

1. The configured PostgreSQL/Supabase connection is currently unusable from this environment. `/health/ready` returns 503 and persistent citizen/admin writes fail instead of being safely durable.
2. Keycloak citizen PKCE was validated, but the browser client is not used by the admin surface; admin still uses a separate single-user HMAC/password flow. Guest-to-Keycloak identity linking is not implemented.
3. Sinhala STT has safety gates and fallback engines, but there is no real consented held-out audio benchmark, so accuracy is not proven. LLM/provider failure can still produce an English voice fallback.
4. Analytics has durable event truth for several product facts, but operational telemetry remains partly per-process/best-effort, demo seeding remains available, and the dashboard has no date filters, drill-down, export, or complete institutional tenancy model.
5. Notification outbox claiming/retry is implemented, but email delivery failures are currently treated as successful because `send_email()` returns `False` and the caller does not inspect it. Source writes and outbox enqueue are not one transaction.
6. The web client exposes the main chat workflow, but standalone `ServicesPanel` and `DocumentsPanel` components are not mounted. The mobile client currently offers only chat and Keycloak sign-in/out; tasks, notifications, documents, reminders, service guidance, voice, and memory controls are absent.
7. There is no automated browser/mobile E2E suite. Chrome headless only proved that the production web shell renders; native-device auth and the complete authenticated journey remain unverified.

Therefore the correct release status is: **feature-complete prototype / integration-ready, not production-ready**.

## What was inspected

- 64 OpenAPI paths across health, citizens, chat, sessions, memory, preferences, services, applications, documents, voice, analytics, scheduling, tasks, notifications, enrichment, admin, agents, and graph introspection.
- FastAPI routers, identity/RBAC dependencies, OIDC verification, legacy admin auth, orchestration, RAG, embeddings, Qdrant, PostgreSQL store, schema, migrations, telemetry, workers, notification outbox, memory, ingestion, OCR, STT/TTS, and deployment files.
- React/Vite web route selection, citizen shell, chat blocks, voice, documents, Action Center, notification center, admin dashboard, API clients, and Keycloak PKCE client.
- Expo mobile app, API client, Keycloak deep-link client, package/configuration, and web export.
- CI workflow, Make targets, environment validation, Compose configuration, Dockerfiles, nginx proxy, and project memory/plan documents.

## Validation evidence

| Area | Result | Evidence / limitation |
|---|---:|---|
| Backend tests | PASS | `63 passed` with `./.venv/bin/python -m pytest -q` |
| Backend lint | PASS | Ruff passed for `src scripts tests` |
| Web TypeScript/build | PASS | `npm run build` passed; existing Vite dynamic/static chunk warning remains |
| Web lint | BLOCKED | `npm run lint` fails because `eslint` is not installed in `ui` dependencies |
| Mobile TypeScript | PASS | `npx tsc --noEmit` passed |
| Expo config | PASS | `npx expo config --json` passed |
| Expo web export | PASS | `npx expo export --platform web` passed |
| Compose syntax | PASS | `docker compose config --quiet` passed |
| Local Keycloak | PASS | Keycloak 26.7.0 and PostgreSQL containers healthy; realm discovery and JWKS returned; 2 signing keys observed |
| Keycloak PKCE | PASS | Disposable user was created, authenticated through web Authorization Code + PKCE, exchanged for a token, verified by API OIDC code, then deleted |
| Keycloak token contract | PASS | Token audience included `purawasi-api`; API mapped the user to `citizen` and subject matched |
| Gemini | PASS | Live environment probe returned a response |
| Qdrant | PASS | Live environment probe saw 7 collections |
| SMTP | PASS | Live SMTP login succeeded |
| Memory embedder | PASS | MiniLM returned 384-dimensional vectors |
| PostgreSQL/Supabase | FAIL | Live probe reported network failure; API async path reported certificate verification failure; readiness was 503 |
| Browser shell | PARTIAL | Chrome headless found Purawasi shell and Keycloak sign-in; no automated interactive browser E2E |
| Native mobile | NOT VERIFIED | No emulator/device auth/task/notification journey was available |
| Sinhala accuracy | NOT VERIFIED | Evaluation harness exists, but only example/placeholder manifest rows are present |
| Retrieval quality | NOT VERIFIED | Hybrid retrieval code/tests exist, but no real held-out benchmark is present |

## Citizen journey assessment

| Capability | Backend | Web | Mobile | Status |
|---|---|---|---|---|
| Guest start | `POST /citizens/guest` | Automatic bootstrap | Automatic bootstrap | Working in local/test mode |
| Keycloak citizen sign-in | OIDC/JWKS + role mapping | PKCE client connected | PKCE/deep link client connected | Contract verified; full device lifecycle remains |
| Guest-to-account continuity | Demo KYC reuses guest ID | KYC fallback exists but is hidden | Not present | Keycloak identity migration missing |
| Sinhala/Tamil/English chat | SSE agent pipeline | Connected chat UI | Full response parsed after SSE body | Working with provider/configuration caveats |
| Government guidance | KB/CAG/RAG/service agent | Chat blocks show checklist, journey, offices | Not present | Working for seeded/configured data |
| District routing | Services/offices/checklist filters | District selector connected | Not present | Working in web/test path |
| Eligibility/missing documents | Endpoints exist | Missing-document API is not a prominent mounted workflow | Not present | Partially exposed |
| Document OCR/forms | Upload/OCR/PII masking/form guidance | Chat attachment connected; standalone DocumentsPanel is unmounted | Not present | Web path connected; OCR quality/provider needs live matrix |
| Application tracking | Create/status/journey/advance | Only summarized in Action Center; no full application UI | Not present | Simulation, not real submission/status integration |
| Tasks/checklists | Owner-scoped CRUD + idempotent checklist creation | Action Center and “Add to my tasks” connected | Not present | Working in web/test mode |
| Reminders | Durable reminder/outbox/worker | Schedule blocks connected | Not present | Core path exists; worker/provider E2E remains |
| Notifications | In-app + SMTP email/outbox/preferences | Polling NotificationCenter connected | Not present | In-app test path works; delivery semantics need fixes |
| Feedback | Feedback and due-reminder lifecycle | Feedback popup connected | Not present | Working in web/test mode |
| Citizen memory | Consent, facts, episodes, procedures, vector recall | No visible memory settings/inspect/delete UX | Not present | Backend slice exists; governance UX incomplete |
| Voice | STT/TTS/fast answer/LiveKit optional | Browser recording + server STT connected | Not present | STT accuracy and provider failure remain unverified |
| Low bandwidth | Request mode and reduced SSE payload | Toggle connected | Not present | Needs measured budgets/offline behavior |

## Admin journey assessment

The admin dashboard currently renders:

- live observability cards for turns, latency, cost, routes, drift, and errors;
- forecast chart based on a simple linear projection;
- service quality and demand views;
- bottleneck and feedback views;
- community enrichment review with promote/reject actions.

The backend endpoints are real and guarded. However, the intended Keycloak staff model is not complete:

- the realm contains `purawasi-admin-web`, `analyst`, `officer`, and `admin` roles;
- the web admin client still calls `/admin/login` and stores a separate HMAC token in `localStorage`;
- aggregate analytics accepts Keycloak analyst/officer/admin tokens, but enrichment mutation and observability remain on the legacy admin token path;
- `X-User-Role` is not trusted by the backend, but the UI still sends it as a legacy compatibility header;
- no analyst/officer/admin browser E2E proves least-privilege behavior;
- no time range, district/agency scope, export, drill-down, event lineage, or saved report workflow is exposed;
- `POST /admin/seed-demo` remains available and the dashboard does not make the data-mode banner prominent enough for institutional decisions.

The admin surface is therefore **functional for a controlled demo and backend tests, but not a finished institutional analytics product**.

## Component and pipeline findings

### Identity and authorization

Good:

- Keycloak issuer, JWKS, issuer, audience, expiry, and subject claims are verified.
- Role mapping is based on signed realm/client claims rather than raw headers.
- Owner-scoped sessions, applications, tasks, notifications, reminders, and memory are tested against cross-user access.
- Production startup rejects placeholder JWT, encryption, PII, and admin secrets.

Needs improvement:

- `ALLOW_LEGACY_AUTH=true` remains the default migration posture; production must explicitly set it false after all clients are migrated.
- The guest token and Keycloak subject are different identities. There is no secure account-link/claim flow, so guest history, tasks, memory, and reminders can be left behind after Keycloak sign-in.
- Web tokens are held in `sessionStorage`, while legacy/admin tokens and continuity identifiers remain in `localStorage`; this is workable for a prototype but should be replaced with a consistent hardened session model.
- Admin identity must move to Keycloak staff roles and the legacy `/admin/login` path should be retired or isolated.
- Officers/admins can currently request arbitrary citizen memory by ID; sensitive memory access needs explicit scope, audit logging, and purpose/consent policy.

### Agent, RAG, and intelligence

Good:

- Guardrail, language detection, routing, CAG, memory recall, retrieval, service context, synthesis, verification, and persistence are connected in the chat pipeline.
- Sinhala/Tamil/Singlish/Tanglish detection and localized fallback text are covered by tests.
- Hybrid dense/lexical/RRF retrieval has service, district, source, and language filters, citation metadata, duplicate suppression, and fallback behavior.
- Ingestion masks PII before embedding and uses deterministic IDs for re-ingestion.

Needs improvement:

- `MEMORY_EMBED_MODEL` defaults to `all-MiniLM-L6-v2`, which is not the multilingual E5 model described by some memory comments; Sinhala/Tamil semantic recall should be benchmarked with a genuinely multilingual model.
- Embeddings deliberately fall back to deterministic hash vectors when providers/models are unavailable. This keeps demos alive but can make retrieval look healthy while semantic quality is absent. Health must expose `real` vs `stub` mode.
- No held-out Sinhala/Tamil/English retrieval benchmark, freshness SLA, ingestion coverage report, reranker/cross-encoder, or regression threshold is present.
- LLM fallback answers are safe but not equivalent to a functioning intelligence system. Provider, model, prompt, citation, and answer-quality metrics need explicit acceptance thresholds.
- Voice fast-path bypasses the richer full chat graph by design; it should clearly label the reduced workflow and preserve the same safety/citation contract.

### Sinhala STT

Good:

- Audio size/duration limits, empty-audio handling, script/repetition quality metrics, low-quality candidate rejection, fallback ordering, and explicit rejection reasons are implemented.
- An evaluation harness defines CER/WER, silence false-positive, and consent requirements.

Needs improvement:

- The repository contains no real consented Sinhala audio benchmark; accuracy, dialect robustness, code-switching behavior, noise behavior, and false-accept rate are unknown.
- Default local model download/inference is heavy and first-use behavior is not operationally managed.
- A failed voice LLM produces an English “not configured” message even when the citizen speaks Sinhala or Tamil.
- No p50/p95 STT latency, confidence calibration, model/version telemetry, or human correction loop is connected to analytics.

### Tasks, applications, reminders, and notifications

Good:

- Task ownership, cross-user mutation protection, idempotent checklist instantiation, task lifecycle events, outbox idempotency, worker claims, retry/dead states, quiet hours, channel preferences, consent, and in-app notification polling are present.

Needs improvement:

- Application journey is a local simulation. There is no official department API, submitted application record, evidence/document attachment, status webhook, appointment integration, or officer handoff.
- Source mutation plus outbox enqueue is not an atomic transaction. A crash between them can create a citizen action without its notification or vice versa.
- `send_email()` swallows provider errors and returns `False`; `notify()` ignores that return, so an outbox row can become `sent` although SMTP delivery failed.
- There is no push/SMS channel, and preference controls are API-only rather than visible citizen UX.
- Worker liveness, Redis connectivity, backlog age, dead-letter handling, and reminder delivery are not part of readiness or E2E validation.

### Analytics and observability

Good:

- Versioned durable analytics events include source, user/session/request identity, occurrence time, and idempotency.
- Demand counts are restricted to `service_query`/`service_search` rather than every event.
- Notification lifecycle events are represented.
- Demo source/data mode is distinguishable in backend aggregates.

Needs improvement:

- Turn metrics, LLM cost rings, and error rings are still in-process with best-effort persistence. Multi-replica aggregation and restart correctness are not proven.
- Dashboard reads scan broad tables and cache for 15 seconds; production needs indexed rollups/materialized aggregates or a warehouse path.
- Forecast is a simple linear extrapolation, not a validated demand forecast.
- No event catalog, metric definitions, retention policy, PII policy, date filters, drill-down, export, district/agency RBAC, or audit trail is exposed.
- Demo seeding endpoints must be disabled in production and demo data must be isolated by environment/tenant.

### Deployment and operations

Good:

- Local Keycloak Compose realm is reproducible and secret-free.
- Production Compose separates API, worker, Redis, and nginx web proxy.
- Alembic has a versioned baseline over the idempotent SQL schema.
- Production secret checks exist and the nginx proxy handles SSE without buffering.

Needs improvement:

- The local Compose stack still depends on remote managed PostgreSQL/Qdrant through `.env`; it is not a fully self-contained developer or CI stack.
- The current database CA/network configuration is the immediate release blocker. Install the provider CA chain, use a reachable endpoint, and validate both psycopg and asyncpg paths before allowing traffic.
- The root `.venv/bin/uvicorn` launcher has a stale shebang; invoking `python -m uvicorn` works, but the documented `make api` path can fail in this workspace.
- CI does not run UI lint, mobile typecheck/export, migration validation, dependency/security scans, live contract tests, or browser/mobile E2E.
- No backup/restore drill, migration rollback strategy, rate-limit/load test, SLO dashboard, or worker shutdown/recovery test is present.

## Priority remediation plan

### P0 — release blockers

1. Repair PostgreSQL connectivity and TLS. Verify hostname resolution, IPv4/IPv6 behavior, provider CA chain, pooler endpoint, asyncpg connection, Alembic upgrade, schema presence, read/write, and `/health/ready`.
2. Add a real CI quality gate for UI lint, mobile typecheck/export, Alembic/schema checks, dependency vulnerability scan, and API contract tests.
3. Complete Keycloak staff integration: admin-web PKCE, signed role-based backend dependencies for every staff endpoint, role-specific route tests, logout/refresh/expiry, and guest-to-account linking.
4. Add browser E2E for guest chat, Keycloak citizen login, chat persistence, service checklist, task creation/completion, reminder, notification read, document upload, and admin analyst/officer/admin access.
5. Fix notification delivery truth: return/raise on email provider failure, only mark `sent` after provider success, add transaction/outbox coupling, and exercise worker recovery.

### P1 — production capability

1. Build a real consented Sinhala/Tamil benchmark and run a model bake-off with CER/WER, false-speech, noise, dialect, code-switching, latency, and confidence calibration gates.
2. Replace or benchmark the memory embedding model with a multilingual model; add held-out retrieval metrics, ingestion freshness, reranking, and citation correctness tests.
3. Make citizen memory inspectable, exportable, deletable, retention-aware, and identity-linked; add visible web/mobile privacy controls.
4. Connect the standalone Services/Documents capabilities into navigation or remove duplicate dead components; add complete mobile feature parity for Action Center, notifications, service guidance, documents, reminders, and voice.
5. Add analytics date/district/service filters, event lineage, CSV export, role scope, data-mode banner, retention, and durable rollups.
6. Add real application integrations or explicitly rename the current feature “journey planner/simulator” until submission/status integrations exist.
7. Add provider-aware health/readiness: database, Redis, Qdrant, LLM, STT, TTS, OCR, Keycloak, and worker status must report configured/reachable/real/stub separately.

### P2 — one level above

1. PWA/offline citizen mode with cached service packs, queued task updates, conflict handling, and low-bandwidth budgets.
2. Appointment/office hours, geolocation-aware routing, accessibility audit, Sinhala/Tamil screen-reader copy, and SMS/WhatsApp/push delivery where legally and operationally appropriate.
3. Model/prompt registry, answer-quality review queue, hallucination/citation feedback, red-team suite, adversarial multilingual tests, and human escalation.
4. Multi-tenant institutional analytics, audit logs, data residency/retention controls, disaster recovery, and horizontal worker/API scaling.

## Release acceptance gates

The product should not be called fully working until all of the following are true:

- `/health/ready` is 200 against the real production-like database and all required dependencies.
- A fresh Keycloak user can sign in, refresh, sign out, and retain safely linked guest history on web and mobile.
- Staff roles are exercised in browser E2E: analyst read-only analytics, officer scoped operations, admin mutations.
- Sinhala STT passes a real held-out benchmark with published thresholds and no silent wrong transcript acceptance.
- Retrieval has held-out multilingual recall/precision/citation thresholds and a documented index refresh process.
- A citizen can complete the web and mobile service journey through task creation, reminder delivery, notification read, feedback, and memory controls.
- Email/provider failures remain retryable and cannot be recorded as delivered.
- Admin metrics survive restart and multi-instance operation, show live/demo mode clearly, and support date/scope filters.
- CI passes backend, web, mobile, migration, security, and browser/device gates.

## Bottom line

The architecture and core web prototype are real and valuable. Ordinary citizens can already obtain useful government-service guidance, document help, checklists, office routing, multilingual answers, reminders, notifications, and task tracking in the local/test path. Administrators can view real backend analytics and review community reports.

The next engineering focus should be reliability and proof: repair durable database connectivity, finish the identity model, make delivery truth exact, benchmark Sinhala/retrieval quality with real data, connect all client surfaces, and automate the journeys. After those gates pass, the system can move from a remarkable prototype to a dependable citizen service platform.

## 2026-07-24 prototype hardening checkpoint

The pitch/demo path has now been exercised with a self-contained Compose stack. Local PostgreSQL 16, Qdrant, Redis, and the imported Keycloak realm run without the previously configured managed-database dependency. Alembic migrations complete against stock PostgreSQL because Qdrant is the prototype vector store and pgvector is no longer a required local extension. `/health/ready` returned 200 with database, LLM configuration, Qdrant, and Keycloak checks passing.

Completed in this checkpoint:

- guest-to-Keycloak subject continuity migration with an `identity_links` table and owner-scoped row migration;
- Keycloak-first staff/analytics authorization with the legacy admin token retained only as an explicit demo/migration fallback;
- notification email delivery truth: provider failure leaves outbox work retryable and never creates a delivered notification row;
- filtered admin analytics for date, service, district, and source, plus CSV export;
- web mounting of the Services and Documents surfaces;
- mobile Chat, Service Checklist, and My Actions surfaces connected to live backend endpoints, including task completion;
- a CPU-only reproducible API/worker image, small Docker build context, local Postgres/Qdrant/Redis services, migration-on-start, and worker Redis service discovery;
- deterministic regression coverage for identity linking and email failure semantics.

Observed verification for this checkpoint: Ruff passed; backend suite passed with 65 tests; web production build passed; mobile TypeScript passed; Compose config passed; API and worker images built; all Compose services were healthy; live guest checklist/task flow, admin analytics filters, CSV export, Keycloak discovery, Qdrant `/healthz`, and `/health/ready` passed.

This is pitch-ready prototype status, not production certification. Remaining proof gates are a real held-out Sinhala STT benchmark, interactive browser/native E2E, real notification provider acceptance, official-government application integrations, multi-instance telemetry/retention governance, and production Keycloak staff provisioning with legacy auth disabled.
