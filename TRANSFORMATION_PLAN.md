# Purawasi Remarkable Transformation Plan

Status: **ACTIVE**  
Owner and sole commit author: **KusalPabasara `<kusalpabasararcg@gmail.com>`**  
Started: **2026-07-24**  
Last updated: **2026-07-29**
Current phase: **Pitch expansion — omnichannel citizen access planning**
Overall completion: **0/10 phases fully production-verified**

This is the living execution plan for turning the current Purawasi prototype into a reliable, secure, measurable, production-ready citizen platform. It is not an ideas-only document. Every item has a verification gate, and every completed vertical slice must update this file in the same commit.

## 1. Outcome

Purawasi will become a multilingual digital government companion where:

- Sinhala voice input is accurate enough for real citizen tasks, rejects silence and uncertainty safely, and never silently invents a query.
- Every citizen-facing action—query, checklist, task, reminder, notification, feedback, application step, and memory—is connected through authenticated APIs and persistent storage.
- Keycloak provides standards-based identity, SSO, role mapping, session lifecycle, and secure admin access.
- Each citizen has a private, consent-aware memory and preference model that learns from repeated service intents without storing unsafe raw PII.
- Qdrant contains versioned, high-quality official and community knowledge with native hybrid retrieval, reranking, freshness, provenance, and measurable relevance.
- Admin analytics use real events and real database aggregates. Demo data cannot appear in production dashboards.
- Every merge is test-gated, traceable, authored only by KusalPabasara, committed as a meaningful vertical slice, and pushed after verification.

## 2. Current diagnosis

| Area | Current implementation | Main gap |
|---|---|---|
| Sinhala STT | Fine-tuned Whisper-small selected mainly from the UI Sinhala hint, then Groq/local fallbacks | First non-empty transcript can win without calibrated confidence; no representative Sinhala eval corpus, intent metric, alternatives, audio-quality contract, or citizen correction loop |
| Admin analytics | Real endpoints exist for telemetry, bottlenecks, feedback, service quality, enrichment, and linear forecasts | Dashboard richness can be supplied by demo seed routes; telemetry is partly per-process; metrics lack a complete event taxonomy, durable LLM-call records, drill-down provenance, robust time filters, and operational definitions |
| Notifications | Persistent in-app notifications, reminder scheduling, polling UI, SMTP option, idempotent outbox, status-guarded worker claims, and retry/dead-letter state | Preference center, timezone policy, delivery history/provider semantics, push channel, and full end-to-end worker tests remain |
| Citizen todo/checklist | Service checklists and application journeys render in chat; persistent owner-scoped tasks and web Action Center are connected | Dependencies, evidence/document links, application-task sync, mobile UI, and full E2E remain |
| Authentication | Custom HMAC migration path plus Keycloak OIDC verification seam, analytics staff-role authorization, and local PostgreSQL-backed Keycloak realm | Browser/mobile OIDC adapters, MFA/session policy, identity links, and remaining staff-route migration are not complete |
| Citizen memory | Short-term turns, facts, episodes, procedures, vector recall, and basic service affinities exist | Facts are weakly extracted, not deduplicated/confirmed/expired, lack consent and edit/delete UI, and are not anchored to a durable external identity |
| Vector/RAG | Qdrant wrapper, dense search, application-side lexical scan, RRF, parent-child chunk metadata, source labels | Remote lexical search scrolls only a bounded payload window; no native sparse vector, reranker, relevance eval set, embedding versioning, blue/green reindex, freshness score, or model bake-off for Sinhala/Tamil |
| Tests | 48 hermetic tests cover chat, auth, Keycloak realm contract, multilingual text, services, tasks, notifications, enrichment, memory, and STT safety | Live STT audio/model benchmark, live Keycloak lifecycle suite, analytics truth tests, browser/mobile E2E, retrieval benchmark, load test, and CI gate remain |

Immediate security defects to close during Phase 0/2:

- `POST /notifications/{notification_id}/read` does not verify that the notification belongs to the caller.
- `POST /services/feedback-done` updates a reminder by ID without verifying ownership.
- A broad authorization audit is required for applications, documents, reminders, memory, sessions, admin routes, and service packs.

## 3. Target architecture

```text
Citizen web/PWA + Expo mobile + Admin web
        |
        | OIDC Authorization Code + PKCE
        v
Keycloak realm: purawasi
  roles: citizen | officer | analyst | admin
  clients: web | mobile | admin-web | api | worker
        |
        v
FastAPI resource server
  JWKS validation + subject-to-citizen mapping + policy dependencies
        |
        +--> Chat/voice orchestrator
        |      +--> calibrated Sinhala STT gateway
        |      +--> RAG + reranker + citations
        |      +--> citizen memory and task planner
        |
        +--> Citizen action service
        |      +--> tasks/checklists/applications/reminders
        |      +--> transactional outbox -> Arq workers -> in-app/email/web push
        |
        +--> Append-only domain event service
               +--> PostgreSQL source of truth
               +--> materialized/summary analytics views
               +--> admin drill-down and alerts

Qdrant versioned collections
  gov_kb_vN: dense + sparse + optional late-interaction vectors
  citizen_memory_vN: strict subject filter + expiry + embedding version
  faq_cache_vN: reviewed cache entries only
```

## 4. Non-negotiable engineering rules

1. No feature is “done” because a component renders. It must persist, authorize, fail safely, expose health/metrics, and pass tests from UI to storage.
2. No demo data in production analytics. Demo fixtures use a separate environment or tenant and are visibly labeled.
3. No raw NIC, passport number, phone, email, address, access token, audio, or transcript is embedded unless policy explicitly allows the masked form.
4. Keycloak `sub` is the external identity key; an internal immutable citizen ID remains the domain key. Identity linking is explicit and audited.
5. An STT transcript below confidence/quality thresholds is shown for confirmation or retried. It is not sent silently as the citizen's intent.
6. Government facts carry source URL, source authority, fetched/verified date, content hash, and freshness status.
7. Analytics definitions are versioned. Every dashboard value must identify its source table/event and filter window.
8. Every data mutation has ownership or role authorization tests.
9. Every completion updates this plan, records verification evidence, commits using KusalPabasara's configured Git identity, and pushes the commit.
10. Prefer many meaningful vertical-slice commits; never create empty, cosmetic, or knowingly failing commits merely to increase the count.

## 5. Delivery status board

Allowed status values: `NOT STARTED`, `IN PROGRESS`, `BLOCKED`, `DONE`, `VERIFIED`.

| Phase | Deliverable | Status | Verification evidence | Commit |
|---|---|---|---|---|
| 0 | Deterministic baseline, CI gates, data-flow inventory | IN PROGRESS | Ownership/tooling slice verified; lifecycle and CI gates remain | pending |
| 1 | Sinhala STT quality system | IN PROGRESS | Safety-aware result contract, maximum-duration rejection, consent-aware manifest schema, CER/WER metric runner, dry-run validation, and low-quality candidate fallback verified; private corpus/model bake-off remains | `2d6cb54` |
| 2 | Keycloak identity and authorization | IN PROGRESS | OIDC verification seam, role mapping, analytics staff authorization, pinned local Compose realm/clients, live discovery/JWKS/token verification, browser PKCE client, mobile PKCE/deep-link client, and contract/build/smoke tests verified; full interactive login/identity links and remaining staff routes remain | `36eba1d` |
| 3 | Citizen tasks, reminders, and notifications | IN PROGRESS | Owner-scoped task API, checklist instantiation, lifecycle events, Action Center aggregation, web task controls, idempotent outbox delivery, persisted preference/consent policy, quiet-hour deferral, and worker claim/retry path verified; mobile sync, provider delivery, and full E2E remain | `7af6fd0` |
| 4 | Real event pipeline and analytics source of truth | IN PROGRESS | Versioned durable event envelope, idempotency, cache invalidation, event-based demand aggregation, live/demo source reporting, and notification lifecycle events verified; retention, warehouse rollups, and full admin UI truth pass remain | `8c90c73` |
| 5 | Working admin intelligence application | NOT STARTED | — | — |
| 6 | Private citizen memory and personalization | IN PROGRESS | Owner-scoped memory consent, fact normalization/deduplication, source/session/confidence provenance, and consent-aware fact/episode/procedure/vector recall verified; identity-linked preference learning, deletion/export, and retrieval benchmark remain | `254dace` |
| 7 | Advanced vector retrieval and KB enrichment | IN PROGRESS | Hybrid dense/sparse pooling, multilingual lexical scoring, source/language/service filters, district fallback, duplicate suppression, provenance citations, and retrieval manifest runner verified; reranker/embedding bake-off, freshness, and production Qdrant benchmark remain | `9a6d86a` |
| 8 | UX, accessibility, mobile, and low-bandwidth completion | IN PROGRESS | Web production smoke and mobile Expo web export verified; authenticated device journey, accessibility audit, native-device matrix, and low-bandwidth performance remain | `36eba1d` |
| 9 | Security, operations, release, and recovery | NOT STARTED | — | — |

## 6. Phase 0 — deterministic engineering baseline

Goal: establish evidence we can trust before changing models, identity, or data.

### Work

- Isolate the full pytest process-lifecycle issue; ensure all background tasks, TestClient lifespan tasks, thread pools, and model loaders terminate.
- Set explicit `asyncio_default_fixture_loop_scope = "function"` and remove the pytest-asyncio warning.
- Replace deprecated UTC construction with timezone-aware timestamps.
- Make `scripts/validate_env.py` work both as `python scripts/validate_env.py` and `python -m scripts.validate_env`.
- Add a CI workflow for backend lint/test, UI typecheck/build, migration checks, secret scan, dependency audit, and generated OpenAPI drift.
- Add test markers: `unit`, `integration`, `e2e`, `live`, `stt`, `retrieval`, `keycloak`, `slow`.
- Add an endpoint-contract inventory generated from FastAPI OpenAPI and a UI-to-endpoint coverage map.
- Document all current real, demo, fallback, local-only, and cloud-only paths.
- Add production startup checks for database schema revision, Redis, Qdrant collection versions, Keycloak discovery/JWKS, and worker heartbeat.
- Fix the notification/reminder ownership defects listed in the diagnosis and run a route-by-route IDOR audit.

### Exit gate

- `ruff`, all 33 existing tests, UI build, and new ownership tests terminate with exit code 0 twice consecutively.
- No live external service is called by default tests.
- OpenAPI route inventory has an owner, auth policy, request model, response model, and at least one test for every mutating endpoint.
- CI is green on the pushed commit.

## 7. Phase 1 — Sinhala STT quality system

Goal: make Sinhala transcription measurable, confidence-aware, and recoverable.

### 7.1 Build the evaluation corpus first

- Collect consented, de-identified clips covering at least 30 speakers and balanced gender/age ranges.
- Include Western, Southern, Central, Northern-border, rural, and urban speech patterns where available.
- Include clean rooms, offices, roads, fans, crowds, cheap phone microphones, packet loss, clipping, and short/long utterances.
- Cover official service names, code-switching, Singlish, numbers, dates, NIC/passport terminology, district/office names, and ordinary non-government speech.
- Add pure silence, music, TV/background speech, repeated words, and adversarial/no-speech clips.
- Store audio outside Git. Commit only manifests, consent status, hashes, labels, and synthetic/public fixtures permitted by license.
- Double-review gold transcripts in Unicode Sinhala. Track annotator agreement and disputed segments.

### 7.2 Model bake-off

Benchmark, do not assume, at least:

- Current `Lingalingeswaran/whisper-small-sinhala` baseline.
- Current Groq Whisper large-v3 path.
- A stronger recent Sinhala Whisper candidate such as the SPEAK-ASR medium family, subject to license/model-card validation.
- Azure Speech `si-LK` as a managed candidate when credentials and data policy allow it.
- PocketSphinx only as an offline/command vocabulary experiment, not the default open-dictation engine.

Measure CER, normalized WER, semantic intent accuracy, entity accuracy, silence false-positive rate, hallucinated-token rate, real-time factor, p50/p95 latency, memory, GPU/CPU cost, and failure rate. Sinhala is morphologically rich, so CER and downstream intent/entity accuracy are primary release metrics; WER remains diagnostic.

### 7.3 Replace first-non-empty routing with a calibrated gateway

- Normalize input to 16 kHz mono PCM and record duration, clipping ratio, RMS, estimated SNR, and speech ratio.
- Add WebRTC VAD/Silero VAD before ASR; reject no-speech and excessively short/long audio with an explicit reason.
- Detect spoken language independently. UI language is a prior, never a hard truth.
- Request model-native confidence signals where available: no-speech probability, average log probability, compression/repetition ratio, language probability, and segment stability.
- Build a transcript quality scorer using audio quality, script ratio, model confidence, repetition, illegal-script mix, length, and service-intent plausibility.
- Run the secondary engine only when the primary is uncertain. Compare candidates using confidence plus semantic agreement; never use an LLM to freely rewrite the transcript.
- Use contextual phrase bias for service/district terms only where the engine supports it. Keep the raw transcript and normalized transcript separate.
- Return alternatives and `needs_confirmation=true` for uncertainty.
- Let the citizen edit or replay the transcript before the chat query is submitted.
- Capture explicit “correct/incorrect” feedback and corrected text for evaluation and later consented fine-tuning.

### 7.4 STT API contract

`POST /voice/stt` should return:

```json
{
  "transcript": "...",
  "normalized_transcript": "...",
  "detected_language": "si",
  "language_confidence": 0.0,
  "transcript_confidence": 0.0,
  "engine": "...",
  "model_version": "...",
  "alternatives": [],
  "audio_quality": {"speech_ratio": 0.0, "snr_db": 0.0, "clipped": false},
  "needs_confirmation": false,
  "rejected_reason": null,
  "latency_ms": 0.0,
  "request_id": "..."
}
```

Add `POST /voice/stt/{request_id}/feedback` for consented correctness/correction feedback.

### Provisional exit gate

- Clean-corpus CER ≤ 15%, noisy-corpus CER ≤ 25%, and service-intent accuracy ≥ 90% on the held-out set.
- Silence false-positive rate < 1% and transcript hallucination rate < 2%.
- p95 transcription latency ≤ 2.5 seconds on the chosen production GPU profile; a documented slower fallback is acceptable for CPU/local mode.
- Every uncertain transcript requires citizen confirmation.
- Targets may be tightened after baseline measurement; they may not be relaxed without recording evidence and rationale here.

## 8. Phase 2 — Keycloak identity and authorization

Goal: replace demo/custom authentication with standards-based identity before durable personal intelligence expands.

### Realm and clients

- Add Keycloak to local and production-style Compose with a pinned version, health check, persistent database, and a version-controlled secret-free realm export.
- Realm: `purawasi`.
- Public clients: `purawasi-web`, `purawasi-mobile`, `purawasi-admin-web`.
- Confidential/resource clients: `purawasi-api`, `purawasi-worker`.
- Roles: `citizen`, `officer`, `analyst`, `admin`; use groups for department/district/office scope.
- Web and admin use Authorization Code flow with PKCE S256 and exact redirect URIs/origins.
- Keep browser access/refresh tokens in memory through the OIDC adapter, not localStorage.
- Mobile uses system-browser AppAuth and OS secure storage.
- Require MFA for officers/admins; add brute-force protection, email verification, session timeout, logout, and account recovery policies.

### Backend

- Replace custom admin and citizen token verification with generic OIDC JWT validation against cached Keycloak JWKS.
- Validate signature, issuer, audience/authorized party, expiry, not-before, token type, and required scopes.
- Map realm/client roles and department/district claims into one `Identity` policy object.
- Add reusable dependencies for authenticated citizen, officer scope, analyst, and admin.
- Map Keycloak `sub` to an immutable internal citizen ID in `identity_links`; never use email or NIC as a primary key.
- Preserve anonymous access with an opaque guest session cookie/token, then provide a transactional `claim guest history` flow after sign-in.
- Audit-log login, logout, failed authorization, role changes, guest claims, admin mutations, memory reads/deletes, and exports.
- Workers use client credentials and the narrowest scopes; no user impersonation by default.

### Migration

- Run custom HMAC and Keycloak validation in a short compatibility window.
- Link existing guest data only after proof of control of the guest session and successful Keycloak login.
- Remove `/citizens/kyc/signin`, custom admin login, and localStorage token handling after migration tests pass.
- Keep rollback capability until all active sessions have expired or migrated.

### Exit gate

- Keycloak integration tests cover login, token refresh, logout, expiry, invalid issuer/audience/signature, role mapping, admin MFA policy, guest claim, and IDOR.
- Every protected endpoint has a declared role/scope policy and negative tests.
- No access/refresh token is persisted in browser localStorage.
- Existing citizen history survives a tested guest-to-account migration.

## 9. Phase 3 — citizen tasks, reminders, and notifications

Goal: turn answers and checklists into a working personal action system.

### Data model

- `citizen_tasks`: citizen, service, application, checklist item, title, description, status, priority, due date, dependency, source, district, office, evidence document, completion time, version.
- `task_events`: append-only create/update/complete/reopen/delete events.
- `notification_preferences`: channel, locale, quiet hours, timezone, service categories, consent.
- `notification_outbox`: idempotency key, template, payload, scheduled time, attempt count, lock, next attempt, status.
- `notification_deliveries`: provider response, delivered/bounced/failed/read timestamps.

### API and UI

- `GET /me/tasks` with status/service/date filters.
- `POST /me/tasks`, `PATCH /me/tasks/{id}`, `DELETE /me/tasks/{id}`.
- `POST /me/tasks/{id}/complete` and `/reopen`.
- `POST /me/checklists/{service}/instantiate` to create citizen-owned tasks from the latest checklist version.
- `GET /me/action-center` for tasks, applications, reminders, missing documents, and suggested next actions.
- Full reminder CRUD under `/me/reminders`, not only create/list.
- Move notifications to `/me/notifications`; add ownership checks, mark-all-read, archive/delete, cursor pagination, and unread count.
- Add `/me/notification-preferences` and channel verification.
- Render a persistent Action Center in web/mobile; sync inline chat checklist completion with tasks.

### Reliability

- Use a transactional outbox so task/application changes and notifications cannot diverge.
- Arq workers claim jobs idempotently, retry with exponential backoff, and dead-letter permanent failures.
- Support in-app first, then email and standards-based Web Push. SMS stays out of scope unless separately approved.
- Use citizen timezone and quiet hours. Never fire duplicate reminders after worker restart.
- Add deep links from each notification to the exact task/application/chat.

### Exit gate

- End-to-end test: ask about a service → instantiate checklist → complete tasks → schedule reminder → worker sends notification → citizen opens it → submits feedback → analytics event appears.
- Worker restart, duplicate job, provider timeout, invalid email, and timezone tests pass.
- No citizen can mutate another citizen's task, reminder, preference, or notification.

## 10. Phase 4 — real event pipeline and analytics source of truth

Goal: make every dashboard metric reproducible from real, durable events.

### Event contract

Create a versioned append-only `domain_events` schema:

```text
event_id, event_version, event_type, occurred_at, received_at,
actor_subject_hash, citizen_id_hash, session_id, request_id,
service, district, office, channel, language,
properties_json, source, environment, idempotency_key
```

Initial taxonomy:

- `chat.turn.started/completed/failed`
- `voice.stt.completed/rejected/corrected`
- `retrieval.completed` and `citation.opened`
- `service.viewed`, `checklist.instantiated`, `task.completed`
- `application.started/step_completed/completed/abandoned`
- `reminder.created/sent/failed/opened`
- `notification.delivered/read/actioned`
- `feedback.submitted`, `enrichment.reported/promoted/rejected`
- `auth.login/logout/failed`, `authorization.denied`
- `memory.created/confirmed/used/edited/deleted/expired`

### Implementation

- Emit events server-side after successful domain transactions; never trust client-supplied identity or role fields.
- Persist LLM calls in a durable `llm_calls` table linked to request/session/turn, including provider, model version, tokens, latency, retries, outcome, and estimated/actual cost.
- Replace per-process analytics rings as the source of truth with SQL queries/materialized summaries. Rings may remain only as a cache.
- Add time window, service, district, office, language, route, model, and environment filters to every admin endpoint.
- Define each metric in a metric catalog: formula, inclusion/exclusion, source, owner, freshness, and privacy class.
- Put demo events in a separate `demo` environment/tenant and hide them by default. Disable seed-demo routes in production.
- Add data-quality checks for missing dimensions, duplicates, impossible timestamps, negative latency, and orphan records.

### Exit gate

- Golden-fixture tests calculate every dashboard number from known events and compare exact results.
- Dashboard values survive restart and agree across multiple API workers.
- Every metric supports drill-down to de-identified source events.
- Production cannot enable or mix demo data accidentally.

## 11. Phase 5 — working admin intelligence application

Goal: turn counts into operational decisions.

### Dashboards

- Executive overview: citizens served, task completion, success rate, grounded-answer rate, unresolved rate, active incidents.
- Service funnel: query → checklist → application → step completion → outcome, segmented by district/office/language/channel.
- Bottlenecks: dwell time per step, abandonment, repeated queries, missing documents, office delays, and confidence intervals.
- Voice quality: CER/intent proxy from corrections, rejection rate, engine/model, device/noise bucket, p50/p95, and cost.
- Retrieval quality: no-result rate, low-score rate, citation coverage/open rate, stale sources, official/community mix, evaluation trend.
- Notifications: scheduled, attempted, delivered, failed, read, actioned, and feedback conversion.
- Memory: consent rate, useful-recall rate, corrections/deletions, stale/contradictory memory—never expose raw personal memories in aggregate dashboards.
- Operations: endpoint/worker latency, error rate, queue depth, retries, dead letters, provider status, costs, and budget alerts.

### Intelligence

- Replace the unlabeled linear forecast with backtested forecasts, prediction intervals, and a clear “insufficient history” state.
- Add anomaly detection for sudden demand, latency, STT rejection, failed notifications, and low-grounding spikes.
- Add cohort comparison and minimum-sample warnings to prevent misleading district/office rankings.
- Add issue clustering for feedback and corrected transcripts with a human review queue.
- Add CSV/JSON export with role checks, audit log, privacy suppression, and server-side pagination.

### Exit gate

- No placeholder or seeded value appears in a production-mode UI test.
- Every card has loading, empty, stale, partial, error, and permission states.
- Every chart has source definition, time window, last refresh, sample size, and drill-down.
- Analyst/officer/admin role differences are tested in browser E2E.

## 12. Phase 6 — private citizen memory and personalization

Goal: build one safe, useful memory per citizen after Keycloak identity is stable.

### Memory model

- `memory_items`: citizen, type (`preference`, `profile`, `service_goal`, `constraint`, `procedure`, `episode`), normalized value, masked display value, confidence, source turn, explicit/inferred flag, status, first/last seen, last confirmed, expiry, embedding version.
- `query_signals`: normalized service/intent/entity class, count, recency score, last asked, preferred language/channel; do not use raw PII-bearing query text as the signal key.
- `memory_conflicts`: old/new values, evidence, resolution, resolved by citizen/system.
- `memory_usage`: which memory influenced which answer and whether the citizen accepted/corrected it.
- `memory_consent`: categories allowed, retention, personalization toggle, export/delete status.

### Intelligence flow

1. Complete a turn and verify it was not interrupted or rejected by STT.
2. Mask PII and classify candidate memories.
3. Reject transient facts and unsafe identifiers.
4. Deduplicate against existing items; increase observation count for repeated evidence.
5. Auto-save only low-risk explicit preferences/goals. Queue sensitive or inferred facts for citizen confirmation.
6. Resolve contradictions by recency plus explicit confirmation, never silent overwrite.
7. Retrieve with strict citizen filter, memory type, confidence, freshness, and current intent.
8. Log usage and let the citizen correct, forget, pause, export, or delete memory.

### Personalization

- Frequent service intents drive a transparent “For you” ranking with a visible reason.
- Generate proactive next actions from active tasks/applications, not opaque behavioral profiling.
- Remember preferred language, district, accessibility mode, notification preferences, and active service journeys when consented.
- Decay old frequency signals and expire stale procedural facts.
- Keep memory and analytics identity separate through pseudonymous IDs.

### API/UI

- `GET /me/memory`, `PATCH /me/memory/{id}`, `DELETE /me/memory/{id}`.
- `POST /me/memory/{id}/confirm` and `/reject`.
- `GET/PATCH /me/memory-settings`.
- `GET /me/data-export` and `DELETE /me/account-data` with step-up authentication.
- A “What Purawasi remembers” screen with source, reason, last used, and controls.

### Exit gate

- Tests cover dedupe, conflict, decay, expiration, confirmation, cross-language recall, delete/export, account deletion, and cross-citizen isolation.
- A memory can never be recalled without the exact citizen filter.
- The answer records which memories influenced it.
- User correction immediately changes future retrieval.

## 13. Phase 7 — advanced vector retrieval and KB enrichment

Goal: maximize answer relevance while keeping official evidence fresh and explainable.

### Evaluation before model selection

- Build a trilingual retrieval set with Sinhala, Tamil, Singlish/Tanglish, and English queries mapped to relevant official chunks and hard negatives.
- Include service aliases, office names, forms, districts, fees, dates, and ambiguous multi-service questions.
- Measure Recall@5/10, MRR@10, nDCG@10, official-source precision, stale-source rate, latency, and cost.
- Benchmark current Gemini/hash/MiniLM paths against multilingual candidates such as multilingual-e5-large-instruct and BGE-M3. Low-resource language performance must be measured locally; model-card language count is not proof of Sinhala quality.

### Retrieval architecture

- Move remote lexical retrieval from payload scrolling to Qdrant native named sparse vectors/BM25.
- Store named `dense`, `sparse`, and optional `late_interaction` vectors in a versioned collection.
- Use server-side Qdrant prefetch plus RRF/DBSF; tune weighted RRF only from an evaluation set.
- Rerank the top candidate set with a multilingual cross-encoder/late-interaction model when latency budget permits.
- Search both original-language and translated queries, fuse candidates, and retain which query produced each result.
- Expand child hits to parents selectively, then compress context without losing checklist/table semantics.
- Apply service/district/source filters, authority boost, freshness decay, duplicate suppression, and community confidence.
- Require source URL, department, title, published/fetched/verified timestamps, content hash, language, service, district, and source class.

### Knowledge lifecycle

- Scheduled crawler with conditional requests, robots/rate policy, content hash, diff detection, parser-quality checks, and failed-source alerts.
- Human review for changed fees, deadlines, eligibility, and community promotion.
- Blue/green collections (`gov_kb_vN`) with shadow evaluation, alias switch, and rollback.
- Embedding-version metadata on every point; never mix dimensions/models invisibly.
- Delete/tombstone withdrawn guidance and propagate updates to caches.

### Exit gate

- New retrieval beats baseline by agreed nDCG/Recall margins on held-out trilingual queries without exceeding latency/cost budget.
- Zero known stale fee/deadline answers in the release evaluation set.
- Blue/green reindex and rollback are tested.
- Every answer sentence containing a changeable government fact is supported by a current source or explicitly marked unverified.

## 14. Phase 8 — UX, accessibility, mobile, and low-bandwidth completion

- Make voice transcript confirmation/editing effortless and accessible.
- Build the Action Center, memory controls, notification preferences, and Keycloak account screens for web and mobile.
- Turn web into an installable PWA with offline access to saved checklists/tasks and safe sync conflict handling.
- Add Sinhala/Tamil UI coverage for all new strings; remove hardcoded English from critical flows.
- WCAG 2.2 AA audit: keyboard, screen reader, focus, target size, contrast, reduced motion, live-region announcements, and voice-only completion.
- Add low-bandwidth request budgets, compressed/paginated APIs, cached service packs, and network/offline state UI.
- Browser E2E in Chromium/Firefox/WebKit plus representative Android viewport/device tests.

### Exit gate

- A citizen can complete the primary passport/NIC journey by keyboard, screen reader, voice, and throttled mobile network.
- No critical flow depends on color, hover, uninterrupted connectivity, or English text.
- Web and mobile use the same API contracts and identity/authorization semantics.

## 15. Phase 9 — security, operations, release, and recovery

- Threat-model identity, guest claim, prompt injection, document upload, vector poisoning, notification abuse, admin export, and account deletion.
- Add file type/signature checks, size/page limits, malware scanning hook, OCR sandboxing, quarantine, and retention.
- Add CSRF/CORS/cookie policy review, CSP, HSTS, secure headers, request limits, and dependency/container scanning.
- Use OpenTelemetry traces/metrics/logs with request, session, model, worker-job, and event correlation IDs; never log raw PII/tokens.
- Add Prometheus/Grafana or managed equivalent for service SLOs; keep product analytics in PostgreSQL views.
- Define SLOs for API availability, chat completion, STT latency/quality, queue delay, notification delivery, and retrieval success.
- Add backups, point-in-time recovery, Qdrant snapshots, Keycloak realm/database backup, restore drills, migration rollback, and disaster runbooks.
- Add canary/feature flags for STT models, embeddings, rerankers, memory extraction, and notification channels.
- Load/soak test chat SSE, STT concurrency, Qdrant, admin queries, and reminder bursts.
- Produce a release checklist, operator handbook, privacy policy/data map, incident response, and citizen support handoff.

### Exit gate

- Restore drill succeeds in a clean environment.
- Security and authorization suites pass; high/critical dependency findings are resolved or explicitly accepted.
- SLO dashboards and alerts fire in a controlled game day.
- Production deployment, rollback, and worker recovery are rehearsed.

## 16. Required endpoint connection matrix

Each row must eventually be `VERIFIED` with API, UI, persistence, auth, event, and test evidence.

| Capability | API | UI | Storage/worker | Event | Status |
|---|---|---|---|---|---|
| Keycloak identity | OIDC + `/me/identity` + guest claim | Web/mobile/admin login | Keycloak + `identity_links` | auth events | NOT STARTED |
| Sinhala STT | `/voice/stt`, STT feedback | editable transcript | model gateway + eval store | voice events | NOT STARTED |
| Citizen tasks | `/me/tasks`, checklist instantiate | Action Center/chat blocks | task tables | task events | NOT STARTED |
| Reminders | `/me/reminders` CRUD | task/reminder UI | outbox + Arq | reminder events | NOT STARTED |
| Notifications | `/me/notifications`, preferences | notification center | outbox/delivery tables | delivery/read events | NOT STARTED |
| Feedback | `/feedback`, post-visit flow | feedback UI | feedback/enrichment | feedback events | PARTIAL |
| Memory | `/me/memory`, settings/export/delete | memory center | Postgres + Qdrant | memory events | PARTIAL |
| Retrieval | internal + admin KB health/reindex | citations/source freshness | Qdrant versioned collections | retrieval events | PARTIAL |
| Analytics | filtered admin APIs | admin dashboards | events + SQL summaries | self-monitoring | PARTIAL |
| Applications | `/applications` lifecycle | Action Center/journey | application/task tables | application events | PARTIAL |

## 17. Testing and validation matrix

| Layer | Mandatory checks before commit |
|---|---|
| Python | Ruff, unit tests, async lifecycle, type checking introduced incrementally |
| API | OpenAPI schema, auth/IDOR, validation, error contracts, idempotency, pagination |
| Database | Alembic upgrade from baseline, clean install, rollback where safe, constraints/indexes |
| Keycloak | disposable realm integration tests, JWKS rotation, role/scope, PKCE browser E2E |
| STT | fixed audio benchmark, silence/noise, model fallback, latency, correction feedback |
| Retrieval | frozen trilingual relevance set, recall/MRR/nDCG, stale-source and citation checks |
| Workers | Redis integration, retry/dead-letter/idempotency, restart and concurrency |
| Analytics | golden event fixtures, exact aggregates, filters, multi-worker/restart consistency |
| UI | TypeScript build, component states, Playwright citizen/admin flows, accessibility scan |
| Mobile | TypeScript, Expo smoke, deep link/auth/task/notification flow |
| Security | secret scan, dependency/container scan, malicious upload, injection, rate-limit, audit |
| Performance | SSE load, STT concurrency, admin query p95, reminder burst, low-bandwidth budget |

No commit may be marked `VERIFIED` if its required checks are skipped. Tests requiring unavailable live credentials must use emulators/fakes in CI and be recorded separately as a live-environment gate.

## 18. Commit and push protocol

For every completed vertical slice:

1. Pull/fetch and inspect the current branch without overwriting local work.
2. Implement one coherent behavior across schema/service/API/UI/tests as needed.
3. Run the smallest relevant checks during development, then the mandatory phase gate.
4. Update this plan: status, evidence, decisions, newly found risks, and next slice.
5. Review `git diff`, `git diff --check`, secret scan, generated artifacts, and author configuration.
6. Commit as `KusalPabasara <kusalpabasararcg@gmail.com>` with no `Co-authored-by` trailers or bot authors.
7. Push immediately to the current feature branch. Merge only when the phase gate is green.
8. Record the commit hash in the status board.

Commit prefixes:

- `test:` quality gates/evaluation fixtures
- `fix:` defects and authorization gaps
- `feat(auth):`, `feat(voice):`, `feat(tasks):`, `feat(notifications):`, `feat(memory):`, `feat(rag):`, `feat(analytics):`
- `infra:` Compose, Keycloak, CI, telemetry, deployment
- `docs(plan):` plan-only decisions/status

Planned meaningful commit slices (subject to evidence-driven adjustment):

1. Baseline suite termination and pytest configuration.
2. Environment validator and UTC cleanup.
3. CI backend/UI gates.
4. Endpoint/auth matrix and IDOR fixes.
5. STT eval manifest and metric runner.
6. Audio quality/VAD gate.
7. Calibrated STT result contract.
8. Sinhala engine benchmark adapters.
9. Transcript alternatives and confirmation UI.
10. STT feedback loop and dashboard events.
11. Keycloak Compose and realm export.
12. FastAPI JWKS validation and identity model.
13. Web Authorization Code + PKCE migration.
14. Admin Keycloak roles/MFA flow.
15. Mobile AppAuth integration.
16. Guest-history claim and migration.
17. Route-wide Keycloak authorization tests.
18. Citizen task schema and service.
19. Task/checklist API and ownership tests.
20. Action Center UI.
21. Notification outbox and delivery attempts.
22. Reminder CRUD/timezone/idempotency.
23. Email/Web Push adapters and preferences.
24. End-to-end post-visit feedback flow.
25. Versioned event schema and emitter.
26. Durable LLM/STT/retrieval telemetry.
27. SQL analytics summaries and metric catalog.
28. Filtered/paginated admin APIs.
29. Admin loading/empty/error/stale states.
30. Service funnel and bottleneck drill-down.
31. Voice/retrieval/notification quality boards.
32. Backtested forecast and anomaly alerts.
33. Memory consent and schema.
34. Memory extraction/dedupe/conflict pipeline.
35. Frequency signals and transparent recommendations.
36. Memory center, correction, export, delete.
37. Citizen memory isolation/evaluation suite.
38. Trilingual retrieval evaluation set.
39. Native Qdrant dense+sparse collections.
40. Embedding bake-off and selected version.
41. Reranker, original+translated fusion, freshness.
42. Blue/green KB ingestion and rollback.
43. PWA/offline Action Center.
44. Accessibility and multilingual completion.
45. OpenTelemetry/SLOs/security hardening.
46. Backup/restore and release rehearsal.

## 19. Suggested “one step above” capabilities

These begin only after the foundation phases are verified.

- **Life-event journeys:** “new baby”, “first job”, “moving district”, “starting a business”, “death in family”, or “working abroad” produces a coordinated cross-department plan instead of one service answer.
- **Citizen-owned service wallet:** verified documents, expiry reminders, reusable form fields, and consented sharing—without placing document contents in vectors.
- **Human officer handoff:** package the conversation, sources, completed tasks, missing documents, and consent into a case for an authorized officer.
- **Process mining:** reconstruct anonymized service journeys from events to identify loops, rework, abandonment, and district differences.
- **Policy-change impact simulation:** identify affected checklists, citizens who opted into alerts, stale memories, and queued applications when an official source changes.
- **Evidence graph:** link services, forms, departments, offices, legal instruments, fees, eligibility, and versions for explainable multi-hop answers.
- **Active learning with safeguards:** prioritize STT corrections and retrieval failures for human review; never train on private citizen data without explicit consent and governance.
- **Offline rural mode:** downloadable district/service packs, local task completion, queued sync, and lightweight on-device voice command grammar.
- **Trust center:** show why an answer was recommended, source age, official/community distinction, memory used, and how to correct/delete it.
- **Institution experiments:** measure whether a checklist or reminder actually improves completion, using pre-registered metrics and privacy-safe cohorts.

## 20. Research basis and decision cautions

- Keycloak recommends standards-based OIDC support, and its JavaScript adapter uses Authorization Code flow by default; public browser clients require exact redirect URIs/origins and should keep tokens in memory. See [Keycloak securing-app overview](https://www.keycloak.org/securing-apps/overview) and [Keycloak JavaScript adapter](https://www.keycloak.org/securing-apps/javascript-adapter).
- The local stack pins Keycloak 26.7.0, the current release used for this slice; the official release page and downloads page are the upgrade/security references. See [Keycloak 26.7.0 release](https://www.keycloak.org/2026/07/keycloak-2670-released) and [Keycloak downloads](https://www.keycloak.org/downloads).
- Keycloak supports centralized RBAC/ABAC and service identities, but application-level ownership checks still remain mandatory. See [Keycloak Authorization Services](https://www.keycloak.org/docs/latest/authorization_services/index.html).
- Qdrant supports native dense+sparse prefetch and RRF/DBSF, plus late-interaction reranking. See [Hybrid Queries](https://qdrant.tech/documentation/search/hybrid-queries/) and [Hybrid Search with Reranking](https://qdrant.tech/documentation/advanced-tutorials/reranking-hybrid-search/).
- Azure currently documents Sinhala (`si-LK`) speech support, so it is a valid managed benchmark candidate, not an automatic winner. See [Azure Speech language support](https://learn.microsoft.com/azure/ai-services/speech-service/language-support).
- Multilingual-E5-large-instruct supports many languages but explicitly warns that low-resource languages can degrade and truncates long text; Sinhala evaluation is therefore mandatory. See [multilingual-e5-large-instruct model card](https://huggingface.co/intfloat/multilingual-e5-large-instruct).
- Recent community Sinhala Whisper models provide useful candidates, but small/self-reported evaluations are not enough for deployment decisions. The project must choose from its own held-out corpus and documented licenses. See [SPEAK-ASR model collection](https://huggingface.co/SPEAK-ASR).

## 21. Decision log

| Date | Decision | Reason |
|---|---|---|
| 2026-07-24 | Benchmark Sinhala STT before replacing the current engine | Current failures are real, while public Sinhala model evidence is limited and domain/device dependent |
| 2026-07-24 | Introduce Keycloak before expanding durable citizen memory | Memory must attach to a stable, secure, consented identity |
| 2026-07-24 | PostgreSQL events/summaries become analytics truth | Per-process rings and demo seeds cannot support trustworthy institutional decisions |
| 2026-07-24 | Native Qdrant sparse+dense retrieval replaces payload scrolling | Remote lexical payload scans are bounded and do not scale or rank robustly |
| 2026-07-24 | Every completion updates this plan and is test-gated before push | Keeps delivery status evidence-based and auditable |
| 2026-07-29 | Add Telegram first, then WhatsApp, through one channel-adapter layer | Reaches citizens where they already communicate without duplicating the working agent, memory, task, notification, or analytics services |
| 2026-07-29 | Do not replace PostgreSQL/Pydantic/Python crawling or upgrade React for the pitch | SQLite, a second Node scraper stack, Turborepo, and a framework upgrade add migration risk without improving the judged citizen journey |

## 22. Completion update template

Append an entry after every completed slice:

```text
### YYYY-MM-DD — <slice name>

Status: VERIFIED
Commit: <hash>
Changed: <schema/service/API/UI summary>
Tests: <exact commands and results>
Live validation: <environment/result or not required>
Metrics before/after: <relevant quality/latency/relevance values>
Risks/rollback: <remaining risk and rollback path>
Next: <next smallest vertical slice>
```

## 23. Progress log

### 2026-07-24 — Phase 0 ownership and baseline tooling slice

Status: VERIFIED  
Commit: `911eb04` (`fix: enforce citizen ownership across actions`)  
Changed: direct-script import path for `scripts/validate_env.py`; explicit pytest fixture loop scope; timezone-aware crawler/ingestion timestamps; owner-scoped notification reads, reminder feedback completion, and application lifecycle endpoints; regression tests for cross-user access.  
Tests: `./.venv/bin/python -m ruff check src scripts tests`; `./.venv/bin/python -m pytest -q tests/test_auth.py tests/test_services.py` (16 passed); `./.venv/bin/python -m pytest -q tests/test_enrichment_memory.py` (3 passed); `./.venv/bin/python -m pytest -q tests/test_multilingual_security.py` (6 passed); `./.venv/bin/python scripts/validate_env.py`; `npm run build`; `git diff --check`.  
Live validation: environment validator passed without live probes.  
Metrics before/after: unauthorized notification/reminder/application mutations are now rejected; no production behavior metric changed.  
Risks/rollback: full aggregate pytest exit reporting and CI remain unresolved; revert the slice commit if a downstream compatibility issue is found.  
Next: add CI, endpoint-contract coverage, and deterministic test shutdown.

### 2026-07-24 — Sinhala STT safety-aware contract slice

Status: VERIFIED  
Commit: `18d3b1b` (`feat(voice): add confidence-aware STT safety contract`)  
Changed: `STTResult`/`AudioQuality` API contract; PCM audio quality diagnostics; no-speech/repetition/script safety scoring; detected-language metadata; model/engine/latency metadata; explicit uncertainty and rejection reasons; browser retry gate for low-confidence transcripts; pure STT safety tests.  
Tests: `./.venv/bin/python -m ruff check src scripts tests`; `./.venv/bin/python -m pytest -q tests/test_stt_quality.py tests/test_auth.py tests/test_services.py` (19 passed); `npm run build`; `git diff --check`.  
Live validation: no live audio/provider credentials used; benchmark corpus and model bake-off are the next STT slice.  
Metrics before/after: silent/short/low-quality input now has an explicit rejection/confirmation path; transcript quality remains uncalibrated until the held-out Sinhala corpus exists.  
Risks/rollback: current public model selection is unchanged; quality scoring is a safety heuristic, not a probability.  
Next: add consented Sinhala evaluation manifests, audio fixture runners, model adapters, and calibrated confidence thresholds.

### 2026-07-24 — Keycloak OIDC verification seam

Status: VERIFIED  
Commit: `5f319ca` (`feat(auth): add Keycloak OIDC verification seam`)  
Changed: added typed Keycloak settings and environment examples; cached JWKS-backed RS256 bearer verification with issuer/audience/required-claim validation; Keycloak realm/client role mapping for citizen/analyst/officer/admin; provider-aware `Identity`; explicit legacy-auth migration fallback; analyst RBAC vocabulary; auth/readiness health reporting; CORS correlation header; project memory update; focused provider and role tests.  
Tests: `./.venv/bin/python -m ruff check src scripts tests` (passed); `./.venv/bin/python -m pytest -q tests/test_auth.py tests/test_stt_quality.py tests/test_services.py` (21 passed); `./.venv/bin/python scripts/validate_env.py` (passed); `npm run build` (passed with the existing Vite static/dynamic `api.ts` chunk warning); `git diff --check` (passed).  
Live validation: no Keycloak server was available in the local environment, so network/JWKS validation is fail-closed and provider integration remains pending.  
Metrics before/after: verified claims now have a standards-based backend validation seam; no live auth latency metric until a Keycloak instance is exercised.  
Risks/rollback: legacy HMAC remains enabled by default during migration; a pinned realm export, PKCE clients, identity-link migration, token lifecycle tests, and production `ALLOW_LEGACY_AUTH=false` gate are still required.  
Next: add local Keycloak Compose, a secret-free realm/client export, and disposable integration tests for issuer/audience/signature/expiry/role behavior.

### 2026-07-24 — Citizen Action Center backend slice

Status: VERIFIED  
Commit: `93baaf1` (`feat(tasks): add citizen action center APIs`)  
Changed: added `citizen_tasks` and append-only `task_events` schema; owner-scoped `GET/POST/PATCH/DELETE /me/tasks`; complete/reopen endpoints; idempotent `POST /me/checklists/{service}/instantiate`; aggregate `GET /me/action-center` combining tasks, applications, reminders, unread notifications, and next actions; server-side task analytics events; cross-user regression coverage.  
Tests: `./.venv/bin/python -m ruff check src scripts tests` (passed); `./.venv/bin/python -m pytest -q tests/test_action_center.py tests/test_auth.py tests/test_services.py` (21 passed); `git diff --check` (passed).  
Live validation: exercised against the deterministic in-memory API store; PostgreSQL migration execution and worker delivery are pending.  
Metrics before/after: checklist task creation is now idempotent and task ownership is enforced; no production completion-rate baseline exists yet.  
Risks/rollback: task/notification atomic outbox is not implemented yet, and the UI has no persistent Action Center panel; revert `93baaf1` if the API contract must be withdrawn.  
Next: add web Action Center UI and connect task completion to checklist/application views, then build the notification outbox and worker idempotency slice.

### 2026-07-24 — Web Action Center connection

Status: VERIFIED  
Commit: `cee5e4c` (`feat(ui): connect citizen Action Center`)  
Changed: added a persistent sidebar Action Center with open/completed task controls, owner-authenticated task client methods, live refresh events, checklist-to-task instantiation controls in the chat checklist block and Services panel, and application/reminder/unread-notification context counts.  
Tests: `npm run build` (passed with the existing Vite static/dynamic `api.ts` chunk warning); `git diff --check` (passed).  
Live validation: production bundle compiled; browser interaction and mobile layout still need an automated E2E/device pass.  
Metrics before/after: citizens can now persist and complete checklist tasks from the web client; no task completion baseline exists yet.  
Risks/rollback: the UI currently uses polling/event refresh and the backend still lacks transactional notification outbox semantics; revert `cee5e4c` to remove the web controls without affecting the API slice.  
Next: make reminder/notification delivery idempotent with an outbox and worker claim protocol, then add browser E2E coverage for the full citizen journey.

### 2026-07-24 — Idempotent notification outbox

Status: VERIFIED  
Commit: `37611b3` (`feat(notifications): add idempotent delivery outbox`)  
Changed: added `notification_outbox` schema and indexes; delivery-key deduplication on notification rows; atomic status-guarded claims for local/Postgres stores; reminder enqueue/delivery flow; bounded retry/backoff and dead-letter state; worker cron for reminder and outbox processing; additive migration for existing notification tables.  
Tests: `./.venv/bin/python -m ruff check src scripts tests` (passed); `./.venv/bin/python -m pytest -q tests/test_notifications.py tests/test_action_center.py tests/test_auth.py tests/test_services.py` (23 passed); `npm run build` (passed with the existing Vite static/dynamic `api.ts` chunk warning); `git diff --check` (passed).  
Live validation: exercised with the deterministic in-memory store; PostgreSQL migration execution and real provider failure simulation remain pending.  
Metrics before/after: repeated reminder worker execution now results in one notification row per idempotency key; retry/dead-letter counters are available from the processor result.  
Risks/rollback: email provider success is still treated according to the existing SMTP helper, and task/application writes are not yet transactionally coupled to the outbox; revert `37611b3` to restore direct reminder sends.  
Next: add notification preferences/quiet hours and a disposable worker integration test for provider timeout, stale claim recovery, and retry exhaustion.

### 2026-07-24 — Keycloak analytics staff authorization

Status: VERIFIED  
Commit: `88fe6be` (`feat(auth): authorize analytics with Keycloak staff roles`)  
Changed: aggregate analytics endpoints now accept verified Keycloak `analyst`, `officer`, and `admin` claims through a dedicated dependency, while retaining the legacy admin token during migration; focused Keycloak analyst authorization coverage and project memory update added.  
Tests: `./.venv/bin/python -m ruff check src scripts tests` (passed); `./.venv/bin/python -m pytest -q tests/test_auth.py tests/test_notifications.py tests/test_action_center.py` (14 passed); `git diff --check` (passed).  
Live validation: no Keycloak server was available; the provider verifier is mocked and fail-closed behavior remains covered by the dependency design.  
Metrics before/after: analytics read authorization now has a standards-based staff-role path instead of requiring only the custom admin token.  
Risks/rollback: enrichment mutations and observability routes still use the narrower legacy admin dependency; revert `88fe6be` if analytics migration needs to pause.  
Next: add realm/Compose integration and migrate remaining staff routes with explicit officer/admin scope policies.

### 2026-07-24 — Full-suite verification checkpoint

Status: VERIFIED  
Commit: `c1c6b54` (`docs(plan): record full suite checkpoint`)  
Changed: no product code; verified the accumulated authentication, STT safety, task, notification, multilingual, enrichment, memory, chat, and service slices together.  
Tests: `./.venv/bin/python -m pytest -q` (46 passed); prior gates remain green: Ruff, UI production build, environment validation, and `git diff --check`.  
Live validation: no external provider or Keycloak server was used; all tests are hermetic.  
Metrics before/after: repository-wide deterministic test pass count is 46/46 at this checkpoint.  
Risks/rollback: CI workflow and real-provider integration gates remain outstanding; this documentation-only commit is safe to revert independently.  
Next: continue with disposable Keycloak/worker integration infrastructure, notification preferences, analytics truth tables, and Sinhala held-out benchmarking.

### 2026-07-24 — Deep system audit and release-gate validation

Status: **AUDITED — NOT PRODUCTION READY**

Report: [`SYSTEM_AUDIT_REPORT.md`](./SYSTEM_AUDIT_REPORT.md)

Validated: 63 backend tests, Ruff, web build, mobile TypeScript, Expo config/export, Compose syntax, live Keycloak discovery/JWKS, disposable web PKCE login and API token verification, Gemini, Qdrant (7 collections), SMTP, and MiniLM embeddings.

Blocked or incomplete: configured PostgreSQL/Supabase readiness (network/certificate failure), UI lint dependency, admin Keycloak migration, guest-to-Keycloak identity linking, real Sinhala/retrieval held-out benchmarks, email delivery truth, transactionally coupled outbox writes, browser/mobile E2E, mobile feature parity, mounted standalone Services/Documents panels, and real government application submission/status integrations.

Release decision: the core web citizen prototype and backend contracts are connected and useful, but production readiness is blocked by durable database connectivity and the remaining identity, delivery, quality, and E2E gates. Future work must update this checkpoint and the audit report with exact evidence after each completion.

Next: repair PostgreSQL/TLS, add CI quality gates and browser/device E2E, complete staff Keycloak/identity linking, fix notification delivery semantics, then run real Sinhala and multilingual retrieval benchmarks.

### 2026-07-24 — Local Keycloak Compose and realm integration

Status: VERIFIED
Commit: `53e15bd` (`feat(auth): provision local Keycloak realm stack`)
Changed: added PostgreSQL-persisted local Keycloak 26.7.0 Compose services; imported secret-free `purawasi` realm with citizen/analyst/officer/admin roles; public web/mobile/admin PKCE clients; bearer-only API client; worker client; external issuer/internal Docker JWKS configuration; portable container health probe; setup documentation; realm/config contract tests.
Tests: `./.venv/bin/python -m pytest -q tests/test_keycloak_realm.py tests/test_auth.py tests/test_notifications.py` (13 passed); `./.venv/bin/python -m ruff check src scripts tests` (passed); `docker compose config` (passed); realm JSON parse (passed); `git diff --check` (passed).
Live validation: `docker compose up -d keycloak-db keycloak` started PostgreSQL and Keycloak; OIDC discovery returned issuer `http://localhost:8081/realms/purawasi`; JWKS returned 2 keys; a live worker client-credentials token verified through the API OIDC verifier with `verified=true`, provider `keycloak`, and audience including `purawasi-api`.
Metrics before/after: Keycloak moved from mocked-only configuration to a reproducible local realm and live signed-token verification path.
Risks/rollback: the browser/mobile adapters, MFA policy, identity-link migration, and production deployment remain; the container health probe is process liveness while `/health/ready` is the external readiness check.
Next: add browser PKCE login/refresh/logout and disposable integration tests for expiry, invalid issuer/audience/signature, and role claims.

### 2026-07-24 — Reproducible Sinhala STT evaluation harness

Status: VERIFIED
Commit: `98891af` (`feat(voice): add reproducible Sinhala STT evaluation`)
Changed: fixed the STT safety boundary with a 120-second maximum clip rejection; added native-script-preserving CER/WER metrics; added consent/split/hash-validated JSONL manifest loading; added dry-run and inference report generation with per-sample engine/model/latency/quality data; added silence false-positive, rejection, and confirmation aggregates; added a private-corpus documentation template and metric tests.
Tests: `./.venv/bin/python -m pytest -q` (53 passed); `./.venv/bin/python -m ruff check src scripts tests` (passed); `./.venv/bin/python scripts/evaluate_stt.py config/stt_eval/manifest.example.jsonl --dry-run` (2 manifest rows validated); `git diff --check` (passed).
Live validation: no private or external audio corpus was used; the harness is ready for a consented held-out corpus without placing audio or raw personal transcripts in Git.
Metrics before/after: STT quality is now benchmarkable with explicit CER/WER and silence-false-positive outputs; no production accuracy claim is made until the corpus is populated.
Risks/rollback: this slice does not select a new ASR model or calibrate confidence; revert `98891af` to remove the benchmark contract and duration gate.
Next: populate a consented Sinhala corpus, run the current fine-tuned/Groq/PocketSphinx candidates, and add a semantic service-intent scoring pass.

### 2026-07-24 — Citizen notification preference policy

Status: VERIFIED
Commit: `7af6fd0` (`feat(notifications): add citizen preference policy`)
Changed: added durable `notification_preferences` storage and owner-scoped `GET/PUT /me/notification-preferences`; validated locale/timezone/quiet-hour/channel/consent input; added timezone-aware external-delivery deferral and suppression to the outbox worker; kept push preferences visibly disabled until a real provider adapter exists.
Tests: `./.venv/bin/python -m pytest -q` (55 passed); `./.venv/bin/python -m ruff check src scripts tests` (passed); `git diff --check` (passed).
Live validation: no external email or push provider was invoked; deterministic policy and outbox behavior are covered in the local store.
Metrics before/after: notification delivery now has durable citizen policy semantics instead of treating every queued channel as immediately deliverable.
Risks/rollback: task/application writes are not yet transactionally coupled to the outbox, and email/push provider delivery remains outstanding; revert the code commit to remove the policy slice.
Next: make analytics event writes durable and reproducible, then connect notification delivery/read/action events to the analytics source of truth.

### 2026-07-24 — Durable analytics event truth

Status: VERIFIED
Commit: `8c90c73` (`feat(analytics): establish durable event truth`)
Changed: added a versioned analytics event envelope with source, citizen/session/request identity, occurrence timestamps, and retry idempotency; added additive PostgreSQL columns/indexes; invalidated analytics caches on every event; restricted demand panels to service query/search events; exposed event source/data-mode metadata; and connected notification created/delivered/suppressed/failed/read lifecycle facts.
Tests: `./.venv/bin/python -m pytest -q` (58 passed); `./.venv/bin/python -m ruff check src scripts tests` (passed); `npm run build` in `ui/` (passed with the existing Vite chunk warning); `git diff --check` (passed).
Live validation: no production database or external provider was used; event idempotency, dashboard derivation, and notification lifecycle coverage are deterministic and persistent in the local store abstraction.
Metrics before/after: admin demand is now reproducible from typed event records rather than all event rows or service-interest table scans; notification delivery state leaves durable analytics evidence.
Risks/rollback: existing historical rows are labeled `legacy` by the additive migration; warehouse retention/rollups, richer admin visualizations, and cross-device E2E remain outstanding. Revert `8c90c73` to remove this event contract.
Next: enrich citizen memory with consented, deduplicated facts and retrieval provenance, then benchmark vector retrieval against Sinhala/Tamil/English queries.

### 2026-07-24 — Consented citizen memory enrichment

Status: VERIFIED
Commit: `254dace` (`feat(memory): add consented citizen enrichment`)
Changed: added owner-scoped `GET/PUT /memory/preferences`; added durable memory consent state; extended facts with source/session/confidence provenance; normalized and deduplicated fact writes; propagated provenance into vector payloads and recall; and suppressed all durable/vector memory tiers when a citizen disables memory.
Tests: `./.venv/bin/python -m pytest -q` (60 passed); `./.venv/bin/ruff check src scripts tests` (passed); `git diff --check` (passed).
Live validation: no external Qdrant or LLM provider was used; consent, ownership, deduplication, and local vector-store behavior are deterministic.
Metrics before/after: repeated or whitespace/case-variant fact extraction no longer creates duplicate durable facts; memory writes and recall now honor an explicit citizen choice.
Risks/rollback: existing legacy facts receive legacy provenance defaults through the additive schema path; deletion/export, Keycloak identity-link migration, and multilingual retrieval quality benchmarking remain. Revert `254dace` to remove the consent/provenance slice.
Next: upgrade vector retrieval with multilingual hybrid scoring, payload filters, reranking, and a held-out benchmark.

### 2026-07-24 — Hybrid vector retrieval upgrade

Status: VERIFIED
Commit: `9a6d86a` (`feat(rag): upgrade hybrid retrieval evaluation`)
Changed: added language/source filters and indexed Qdrant payload fields; improved sparse token scoring for Sinhala/Tamil/English; increased hybrid candidate pools; preserved explicit filters during district relaxation; added official-source and exact-term reranking signals; deduplicated repeated chunks; added district/language citation metadata; and added `scripts/evaluate_retrieval.py` with a consent-safe JSONL manifest contract.
Tests: `./.venv/bin/python -m pytest -q` (62 passed); `./.venv/bin/ruff check src scripts tests` (passed); `python scripts/evaluate_retrieval.py config/retrieval_eval/manifest.example.jsonl --dry-run` (2 samples validated); `npm run build` in `ui/` (passed with the existing Vite chunk warning); `git diff --check` (passed).
Live validation: no remote Qdrant or embedding provider was used; deterministic local Qdrant fixtures validate source/language filtering and duplicate suppression.
Metrics before/after: retrieval now has measurable recall@k tooling and explicit provenance filters; no accuracy claim is made until a held-out Sinhala/Tamil/English corpus is populated.
Risks/rollback: the current hash/local fallback remains non-semantic when real embeddings are unavailable; cross-encoder reranking, embedding model bake-off, freshness/versioning, and production Qdrant load tests remain. Revert `9a6d86a` to remove this retrieval slice.
Next: connect browser/mobile auth and run the complete citizen journey E2E, then populate real Sinhala STT/retrieval held-out benchmarks.

### 2026-07-24 — Browser/mobile Keycloak PKCE clients

Status: VERIFIED
Commit: `36eba1d` (`feat(auth): connect web and mobile Keycloak PKCE`)
Changed: added browser Authorization Code + PKCE login/callback handling for `purawasi-web`; kept OIDC browser tokens in session storage; routed web citizen API helpers through the OIDC bearer token when present; added Expo AuthSession/WebBrowser PKCE flow with `purawasi://oauth/callback`; kept mobile tokens in memory; and added local web/mobile Keycloak configuration.
Tests: `./.venv/bin/python -m pytest -q` (62 passed); `npm run build` in `ui/` (passed with the existing Vite chunk warning); `npx tsc --noEmit` in `mobile/` (passed); `npx expo config --json` (passed); `npx expo export --platform web` in `mobile/` (passed); Chrome headless production-preview boot smoke found the Purawasi shell and `Sign in with Keycloak`; `git diff --check` (passed).
Live validation: the local Keycloak realm/token verifier was previously exercised live; this slice validates client boot and PKCE wiring but does not claim an interactive human login because no disposable Keycloak user credentials were provisioned for browser automation.
Metrics before/after: browser/mobile auth is now connected to the provisioned public clients instead of relying only on guest/demo KYC paths; native device latency and login completion metrics are not yet available.
Risks/rollback: interactive login, refresh/logout, guest-to-Keycloak identity linking, admin PKCE, and native Android/iOS deep-link tests remain. Revert `36eba1d` to remove the client auth adapters.
Next: run a disposable user login/refresh/logout E2E against Keycloak, then finish the Sinhala STT model bake-off with consented held-out audio.

### 2026-07-24 — Sinhala STT candidate safety fallback

Status: VERIFIED
Commit: `2d6cb54` (`fix(voice): gate low-quality Sinhala candidates`)
Changed: low-quality non-empty Sinhala fine-tuned/PocketSphinx candidates are now rejected before acceptance and the configured Groq/local Whisper fallback gets a chance; valid no-speech and inference-failure reasons are separated; duplicated correction-prompt instructions were removed.
Tests: `./.venv/bin/python -m pytest -q` (63 passed); `./.venv/bin/ruff check src scripts tests` (passed); `git diff --check` (passed).
Live validation: no external audio/model provider was used; the fallback decision is covered with deterministic candidate-quality tests.
Metrics before/after: a fragile non-empty Sinhala transcript can no longer bypass the safety threshold; CER/WER accuracy is still unknown without held-out audio.
Risks/rollback: fallback quality and latency depend on configured providers, and the current fine-tuned model is not replaced without evidence. Revert `2d6cb54` to remove the gate.
Next: populate the consented Sinhala corpus and run the existing evaluation harness across fine-tuned, Groq, and local candidates.
## Prototype hardening checkpoint — 2026-07-24

The implementation has reached a reliable self-contained pitch/demo baseline. Compose now provisions local PostgreSQL, Qdrant, Redis, and Keycloak; migrations run on API startup; the worker uses the Compose Redis hostname; and the API image is CPU-only and reproducible. The citizen path covers guest chat, service checklists, task/action-center completion, notifications, and web/mobile surface navigation. Admins have Keycloak-first access with demo fallback, filtered analytics, and CSV export.

Verification gate passed: 65 backend tests, Ruff, web build, mobile TypeScript, Compose config, image builds, live `/health/ready`, database migration, Qdrant health, Keycloak discovery, citizen checklist/task journey, and admin analytics export.

Prototype-only boundaries remain explicit: no claim is made for production government-system application submission, held-out Sinhala STT accuracy, interactive browser/native E2E, real SMTP/push delivery, multi-instance analytics retention, or legacy-auth removal before staff Keycloak provisioning.

Next work after the pitch is proof automation: Playwright/mobile smoke journeys, disposable Keycloak role tests, consented Sinhala benchmark execution, retrieval benchmark publication, and production integration adapters.

## 24. Omnichannel citizen-access and pitch upgrade plan — 2026-07-29

### 24.1 Pitch outcome

The strongest addition from the compared platform is **WhatsApp + Telegram access**. The product story becomes:

> Government services where citizens already communicate—web, mobile, Telegram, and WhatsApp—with one trusted multilingual assistant, one citizen memory, one task list, and one analytics truth.

This is more valuable to the pitch than changing frameworks. A citizen should be able to ask a Sinhala, Tamil, or English government-service question in a familiar messaging app, receive official-source guidance and a checklist, save that checklist to the same account, receive a reminder in the same channel, and contribute a real channel event to the admin dashboard.

### 24.2 What to adopt from the compared stack

| Capability | Decision | Purawasi action | Pitch value |
|---|---|---|---|
| WhatsApp | **ADOPT — second channel** | Use Meta WhatsApp Cloud API, verified webhooks, test number for the prototype, delivery-status callbacks, and approved templates for proactive reminders where required | Very high: broad citizen familiarity and low installation friction |
| Telegram | **ADOPT — first channel** | Use Telegram Bot API webhook mode, secret-token verification, text/voice/document updates, inline buttons, and outbound messages | Very high: fastest credible live omnichannel demonstration |
| English/Sinhala/Tamil | **EXPAND** | Reuse existing detection, retrieval, synthesis, STT, and locale preferences in every channel | Very high: directly supports inclusion and Sri Lankan relevance |
| Gemini + Vertex AI ADC | **ADOPT LATER, WITHOUT A REWRITE** | Keep the provider abstraction; migrate the Python Gemini path toward the official `google-genai` SDK and Vertex ADC/service identity for a managed deployment while preserving local deterministic fallback | Medium: stronger government-cloud security and credential story |
| Product/price SQLite catalog | **DO NOT COPY** | Keep PostgreSQL as the service/checklist/task/event source of truth and Qdrant for retrieval. Model government fees/forms/offices as versioned service-catalog records, not a separate SQLite database | Low benefit and harmful data duplication |
| Cheerio + Puppeteer | **BORROW THE IDEA, NOT THE STACK** | Keep the existing Python `httpx` + Trafilatura/BeautifulSoup crawler; add Playwright only as a fallback for JavaScript-rendered government pages | Medium: improves coverage without maintaining a second scraper runtime |
| React 19 | **DEFER** | Keep the verified React 18/Vite/Tailwind client until after the pitch; upgrade only with a component and browser regression pass | No visible pitch benefit now |
| Turborepo | **DEFER/REJECT FOR NOW** | Keep the current Python + web + Expo repository and Makefile/Compose workflow. Introduce workspace orchestration only when build caching becomes a measured bottleneck | Low pitch value |
| Zod | **SELECTIVE ADOPTION** | Continue Pydantic as the API authority; use Zod in the web client only for complex citizen forms and webhook/admin configuration schemas that need runtime validation | Medium reliability value, low demo visibility |
| Docker Compose | **KEEP** | Extend the existing self-contained stack with optional channel profiles and a local webhook fixture service; never store provider tokens in Compose files | High demo repeatability |

### 24.3 Target channel architecture

```text
Web / Expo / Telegram / WhatsApp
                |
                v
        Channel ingress adapters
  verify -> normalize -> deduplicate -> enqueue -> HTTP 2xx
                |
                v
     Shared conversation application service
 language -> guardrail -> route -> memory -> RAG -> answer/checklist
                |
       +--------+---------+
       |                  |
       v                  v
Channel renderer     Citizen services
text/buttons/files   tasks/reminders/applications
       |                  |
       +--------+---------+
                v
     Existing durable notification outbox
 in_app | email | telegram | whatsapp
                |
                v
 Delivery receipts + append-only analytics events
```

The adapters must call the current orchestration and domain services directly. They must not maintain separate bot logic, separate citizen memory, separate answers, or a separate service catalog.

### 24.4 Shared channel contract

Add a provider-neutral channel interface with these responsibilities:

- Verify webhook authenticity before parsing citizen data.
- Normalize Telegram/WhatsApp payloads into `InboundChannelMessage` with provider, provider message ID, external sender ID, chat ID, message type, text/media reference, locale hint, and received time.
- Use the provider message ID as an idempotency key so webhook retries cannot create duplicate replies, tasks, or analytics events.
- Acknowledge the webhook quickly and queue processing in Redis/Arq; never keep Meta or Telegram waiting for LLM inference.
- Render orchestrator events into channel-safe text, official-source links, numbered checklists, compact buttons, and clear fallback messages.
- Send outbound messages through the existing outbox and record accepted, sent, delivered, read, failed, retrying, and dead states from provider receipts.

Suggested modules:

```text
src/channels/base.py
src/channels/telegram.py
src/channels/whatsapp.py
src/services/channel_service/dispatcher.py
src/services/channel_service/renderer.py
src/api/routers/channel_webhooks.py
```

### 24.5 Identity, consent, and data model

Create an additive migration with:

- `channel_accounts`: internal citizen ID, provider, protected external user ID, protected chat/address ID, preferred language, linked/verified time, consent state, and last activity.
- `channel_link_codes`: hashed one-time code, citizen ID, expiry, attempt count, and consumed time.
- `channel_messages`: provider message ID, direction, normalized type, status, correlation ID, session ID, timestamps, and minimal redacted metadata. Do not duplicate full private message history unless the citizen has explicitly consented.

Identity rules:

- Unlinked channel users may ask public government-information questions as guests.
- Memory, saved tasks, application status, and personalized notifications require account linking.
- A signed-in citizen generates a short-lived code in the web/mobile account page and sends `/link CODE` to the bot.
- Never treat a Telegram username, chat ID, WhatsApp display name, or phone number alone as proof of a Keycloak identity.
- Citizens can view linked channels, disable notifications per channel, unlink a channel, and delete channel-derived memory.

### 24.6 Delivery sequence

#### Slice A — provider-neutral foundation

- Extract a reusable conversation application service from the SSE route while preserving the current web stream.
- Add normalized inbound/outbound channel models, renderer, provider interface, and configuration validation.
- Extend preferences from `in_app/email/push` to `telegram/whatsapp`, defaulting both to disabled until linked and consented.
- Extend the existing outbox rather than creating a second queue.
- Add channel dimensions to durable analytics events and admin filters.

Exit gate: fixture-driven channel messages produce the same service route, language, source citations, and checklist semantics as web chat; duplicate provider IDs produce exactly one domain action.

#### Slice B — Telegram live vertical slice (pitch priority 1)

- Create the bot through BotFather and store its token only in runtime secrets.
- Add `POST /webhooks/telegram` and verify `X-Telegram-Bot-Api-Secret-Token`.
- Configure an HTTPS webhook for deployed/sandbox testing; use polling only for local development.
- Support `/start`, `/help`, `/language`, `/link`, `/tasks`, `/reminders`, and normal text questions.
- Render checklist items with inline actions such as **Save checklist**, **My tasks**, and **Remind me**.
- Accept Telegram voice notes through the existing STT safety pipeline; ask for confirmation when confidence is low.
- Accept supported documents through the existing document/OCR path with size/type limits and explicit consent.

Exit gate: a new Telegram user asks one Sinhala and one English question, receives a grounded answer and checklist, links to a Keycloak citizen, saves/completes a task, and receives an idempotent reminder. Admin analytics show `channel=telegram`.

#### Slice C — WhatsApp Cloud API vertical slice (pitch priority 2)

- Provision a Meta developer app, WhatsApp Business Account/test number, access token, phone number ID, webhook verify token, and app secret outside Git.
- Add `GET /webhooks/whatsapp` for subscription challenge and `POST /webhooks/whatsapp` for events.
- Validate webhook signatures, normalize inbound messages/status callbacks, and subscribe the app to the WABA.
- Support text first, then interactive list/button messages, voice notes, and document uploads.
- Register multilingual reminder templates where proactive outbound messaging requires them.
- Persist Meta message IDs and delivery/read/failure callbacks into the outbox and analytics truth.

Exit gate: the Meta test number completes the same citizen query/checklist/reminder journey, webhook retries are idempotent, invalid signatures fail closed, and delivery status is visible to admins. A production-number claim is prohibited until Meta onboarding and template acceptance are complete.

#### Slice D — unified operations and human handoff

- Add admin filters for channel, language, service, delivery state, response latency, containment, handoff, and failure reason.
- Add an officer handoff action that packages the citizen's question, verified sources, checklist state, and consent—not unrestricted conversation history.
- Add channel health probes, webhook age, queue depth, provider latency, delivery success, duplicate rate, and dead-letter alerts.
- Add provider circuit breakers and a web fallback link when a channel is degraded.

Exit gate: admins can compare demand and delivery quality by channel without exposing message contents or citizen identifiers.

### 24.7 Pitch demo script

1. A citizen sends a Sinhala passport question through Telegram or the WhatsApp test number.
2. The assistant answers in Sinhala, shows official-source links, and returns a short document checklist.
3. The citizen taps **Save checklist** and **Remind me tomorrow**.
4. The linked web/mobile Action Center immediately shows the same task; completing it in either surface updates the shared backend.
5. The worker sends one reminder through the chosen channel and records its delivery state.
6. The admin dashboard filters to that channel and shows the real service query, language, latency, task conversion, and delivery event.

This demonstrates multi-agent intelligence, multilingual inclusion, cross-channel continuity, persistent action, and evidence-based administration in one short story.

### 24.8 Security and reliability gates

- Telegram webhook secret header is mandatory in deployed mode; WhatsApp challenge and request signatures fail closed.
- Provider tokens, app secrets, verify tokens, phone IDs, and bot tokens exist only in secret storage/environment variables and are redacted from logs.
- Webhooks acknowledge only after durable deduplication/enqueue; LLM and STT work happens asynchronously.
- Per-sender/channel rate limits, file-size/type limits, malware/OCR isolation, and abuse controls are tested.
- Channel identifiers are encrypted or pseudonymized at rest and excluded from embeddings and analytics exports.
- Consent, quiet hours, locale, unlinking, retention, export, and deletion apply consistently to all channels.
- Outbound failures remain retryable/dead-lettered and can never be reported as delivered without a provider receipt or explicitly labeled provider acceptance.
- A provider outage cannot break web/mobile chat or the Action Center.

### 24.9 Test matrix

| Layer | Required proof |
|---|---|
| Unit | Signature/secret verification, payload normalization, renderer limits, locale mapping, idempotency keys, link-code expiry |
| Integration | Webhook -> Redis -> orchestrator -> outbox -> provider stub -> durable events; duplicate and out-of-order callbacks |
| Security | Forged signature, replay, cross-user link code, enumeration, oversized media, malicious filename, PII log scan |
| Live Telegram | `getMe`, webhook status, trilingual text, button action, reminder delivery, voice-note confirmation |
| Live WhatsApp sandbox | Challenge, signed inbound message, outbound test message, status callback, template path if available |
| Cross-channel E2E | Start as guest in a channel, link Keycloak account, see the same task on web/mobile, unlink, verify personalized access is revoked |
| Admin | Channel filter/export, delivery funnel, latency/error state, no raw citizen identifiers |

### 24.10 Scope control and honest claims

For the competition, a complete Telegram vertical slice plus a verified WhatsApp Cloud API sandbox journey is stronger than two partially working bots. If Meta onboarding is delayed, present WhatsApp as **Cloud API sandbox validated** and demonstrate Telegram live. Do not simulate provider delivery as real.

The official implementation references are the [Telegram Bot API](https://core.telegram.org/bots/api), [Meta WhatsApp Cloud API overview](https://developers.facebook.com/docs/whatsapp/cloud-api/overview), [Meta's official WhatsApp Cloud API collection](https://www.postman.com/meta/whatsapp-business-platform/documentation/wlk6lh4/whatsapp-cloud-api), and [Google Gen AI SDK/Vertex AI guidance](https://cloud.google.com/vertex-ai/generative-ai/docs/sdks/overview).

Recommended immediate implementation order:

1. Provider-neutral channel contracts and durable webhook idempotency.
2. Telegram text + checklist + shared task flow.
3. Telegram account linking and reminders.
4. Telegram voice-note path and admin channel analytics.
5. WhatsApp Cloud API test-number text journey.
6. WhatsApp linking, templates, delivery receipts, and media.
7. Human handoff and full cross-channel browser/mobile E2E.

### 24.11 Verified implementation checkpoint — 2026-07-29

The first WhatsApp Cloud API prototype slice is implemented and pushed in commit
`f1653ea`:

- `GET /webhooks/whatsapp` validates Meta's subscription challenge.
- `POST /webhooks/whatsapp` validates `X-Hub-Signature-256`, normalizes inbound
  text/status events, filters the configured phone-number ID, and acknowledges
  quickly after idempotent enqueue.
- Redis provides 24-hour cross-instance callback deduplication when available;
  local single-process fallback is explicitly limited to development/demo use.
- Inbound text uses a pseudonymous channel user and stable session, then follows
  the existing orchestrator, memory, turn persistence, and analytics path.
- Outbound answers use the WhatsApp Graph API text endpoint and are marked
  `accepted_by_provider`; delivery/read callbacks are recorded separately and are
  not misrepresented as delivered.
- `/health` reports WhatsApp client and webhook configuration state without exposing
  secrets. Runtime values remain in `.env`/VPS/GitHub secret storage only.

Verification gate: 70 backend tests passed, including signature forgery rejection,
challenge verification, payload normalization, Unicode-safe message chunking,
outbound request construction, Ruff, and `git diff --check`.

Still required for a live pitch claim: Meta developer/WABA test-number onboarding,
real runtime credentials, a public HTTPS callback, provider status callbacks, and
an end-to-end test message. Account linking, consent/preferences, interactive
buttons/media/templates, outbox integration, and browser/mobile channel E2E remain
the next slices; the prototype must not claim those are complete yet.

## 25. Presentation evidence and model-routing checkpoint — 2026-07-30

This slice converted the judging guidelines and the attached 105-response survey
into a secret-free evidence layer and a repeatable live-demo path:

- Added `PITCH_SURVEY_INSIGHTS.md` with aggregate-only findings, methodology, and
  wording guardrails. The sample is explicitly self-selected and youth-heavy;
  84.8% reported long waiting times, 60.0% complex processes, 59.0% unclear
  requirements, and 80.0% rated official AI-platform usage at 4 or 5 out of 5.
- Added `PITCH_PRESENTATION_AUDIT.md` mapping problem resolution, technical
  justification, narrative, target-user reach, Q&A, demo sequence, and qualified
  claims to the implementation.
- Added optional AgentRouter OpenAI-compatible routing through typed settings and
  `ChatOpenAI`; Gemini remains the default primary provider until a controlled
  quality/latency/cost comparison selects AgentRouter. Health now reports its
  configuration state without exposing the key.
- Fixed the admin browser token precedence bug: a citizen guest token can no
  longer shadow the authenticated admin token when loading observability and
  analytics views.
- Live browser capture verified citizen home, Services checklist/office routing,
  Documents guidance/upload, and admin analytics with filtered export. These real
  captures were added to the local pitch renderer alongside an evidence-labelled
  survey visual.

Verification gate: 72 backend tests passed, Ruff passed, web production build
passed, `git diff --check` passed, local clean demo `/health/ready` returned 200,
and the admin overview endpoint returned 200 with seeded demo telemetry. The
remaining pitch security gate is rotation of credentials that were previously
present in the local `.env`; no such values belong in Git, screenshots, pitch
notes, or browser storage.

### 2026-07-30 — Service tracks, visit timing, and mobile navigation

Status: VERIFIED (local)
Branch: `feature/citizen-service-tracker`
Commits: `d9c8036`, `e331354`, `9139efd`, `fd44b70`, `b77c3a3`, `2e98dab`,
`47d0739`, `b208a47`, `9925644`, `97b47d2`

Nine vertical slices closing the gap between "here is a checklist" and "here is
what to do, when, and what happens if you do not".

**Schema.** Revisions `0003`–`0006`: `service_operations`,
`service_wait_observations`, the two-level `citizen_tasks` hierarchy
(`parent_task_id`, `kind`, `prerequisite_of`, `target_date`, `lead_time_days`,
`position`), `chat_sessions.meta`, and `service_operations.prior_office_minutes`.
All additive; the baseline revision is untouched.

**Timing intelligence.** `config/service_operations.yaml` and
`config/sl_calendar.yaml` seed a transparent synthetic prior for visit duration,
crowding, cut-off times, and closures. The advisor turns them into a concrete
plan; citizen reports through `POST /services/visit-report` blend into a
posterior that promotes a row from `synthetic_prior` to `community_observed`
once it clears the threshold. `GET /admin/analytics/timing` shows where the
estimate and reality disagree.

**Provenance discipline (non-negotiable, enforced by tests).** Timing values
never enter `sources`, so they can never be cited as government evidence. The
synthesis context key is literally `visit_timing_estimate_not_official` and the
prompt requires hedged wording. The calendar is `verified: false` until
reconciled with the official gazette, so closures read "Likely closed". UI
labels say "Planning estimate — not measured data" until real reports exist.

**Tasks.** Checklists now group under a service track with a progress rollup.
Marking a document missing spawns the issuing service as a nested track, with
depth capped at 2 and cycle detection, because the real dependency graph is
cyclic. Critical path takes the longest chain, not the sum.

**Reminders.** `citizen_tasks.due_at` was previously written and never read.
Five rules now feed the existing outbox — `task_due`, `visit_prep` (naming the
documents still unchecked), `prerequisite_lead`, `stalled_track`,
`weekly_digest` — each with a stable idempotency key. Added snooze and
per-type muting; bounded the previously unbounded per-minute reminder scan.

**Follow-ups.** One deterministic, dismissible question per turn, from a
registry of six slots, never on smalltalk/out-of-scope/cache-hit/injection and
never re-asked. Durable slots persist only with memory consent.

**UI.** Action Center is replaced by "My Services": per-track document
checklists, dull-and-group on completion, and a prompt (never an auto-close)
when everything required is ready.

**Two navigation bugs fixed, not styling.** The surface switcher was `lg:flex`
only with its fallback inside the non-chat branch, so on a phone there was no
path from Chat to Services or Documents at all; and My Services was buried in
the hamburger drawer. A persistent bottom nav replaces both.

Verification: 263 backend tests passed (1 pre-existing failure —
`test_agentrouter_provider.py` cannot import the uninstalled optional
`langchain_openai` dev dependency); Ruff passed; `tsc -b` and `vite build`
passed; **new** Playwright harness passed 45 checks across 360/390/768/1024/1440
covering horizontal overflow, viewport spill, a 40px touch-target floor, and
both navigation paths. CI now runs it.

Not verified: no live PostgreSQL, Qdrant, Redis, or worker run in this
environment, so the Alembic revisions and Arq cron entries are reviewed but not
executed against a real database. The holiday dates remain unconfirmed. No
production timing data exists yet — every operations row is still a seeded
prior until citizens report real visits.

Next: run the migrations against the Compose PostgreSQL, reconcile
`config/sl_calendar.yaml` with the official gazette and flip `verified`, and
collect the first real visit reports so at least one service crosses into
`community_observed`.
