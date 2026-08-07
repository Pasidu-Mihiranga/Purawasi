-- Purawasi relational schema (plan §8.2). Apply to Supabase/PostgreSQL.
-- The app also runs with an in-memory store when DATABASE_URL is unset.

-- Vector retrieval is provided by Qdrant in the prototype stack. A hosted
-- Supabase deployment may enable pgvector separately, but local PostgreSQL
-- must not fail migrations just because that optional extension is absent.

-- ── Sessions & memory ───────────────────────────────────────────────
create table if not exists chat_sessions (
    id           text primary key,
    user_id      text not null,
    title        text default 'New conversation',
    kind         text default 'text',          -- text | voice
    turn_count   int  default 0,
    meta         jsonb,                        -- conversation slots, asked/skipped follow-ups
    created_at   double precision
);

-- Additive migration for deployments created before conversation slots existed.
alter table chat_sessions add column if not exists meta jsonb;

create table if not exists st_turns (
    id          text primary key,
    session_id  text references chat_sessions(id) on delete cascade,
    user_id     text,
    role        text,                            -- user | assistant
    content     text,
    language    text,
    meta        jsonb,                           -- timings, route, blocks (assistant turns)
    created_at  double precision
);

create table if not exists mem_facts (
    id          text primary key,
    user_id     text not null,
    text        text,
    kind        text default 'fact',
    source      text default 'conversation',
    session_id  text,
    confidence  double precision default 0.6,
    created_at  double precision
);

create table if not exists mem_episodes (
    id          text primary key,
    user_id     text not null,
    session_id  text,
    summary     text,
    created_at  double precision
);

create table if not exists mem_procedures (
    id          text primary key,
    user_id     text not null,
    service     text,
    step        text,
    status      text default 'in_progress',
    created_at  double precision,
    updated_at  double precision
);

create table if not exists memory_preferences (
    id          text primary key,
    user_id     text not null unique,
    enabled     boolean default true,
    updated_at  double precision,
    created_at  double precision
);

-- Additive memory provenance migration for databases created before consented
-- enrichment was introduced.
alter table mem_facts add column if not exists source text default 'legacy';
alter table mem_facts add column if not exists session_id text;
alter table mem_facts add column if not exists confidence double precision default 0.6;

-- ── Domain ──────────────────────────────────────────────────────────
create table if not exists citizens (
    id          text primary key,
    user_id     text unique,
    name        text,
    district    text,
    email       text,
    created_at  double precision
);

-- Maps an anonymous guest session to an authenticated Keycloak subject once the
-- citizen explicitly signs in. This preserves demo history without using email
-- or NIC as an identity key.
create table if not exists identity_links (
    id            text primary key,
    guest_user_id text not null unique,
    keycloak_sub  text not null unique,
    linked_at     double precision not null
);

create table if not exists services (
    id          text primary key,
    name        text,
    department  text
);

create table if not exists districts ( id serial primary key, name text unique );

create table if not exists offices (
    id          serial primary key,
    service     text,
    district    text,
    name        text,
    address     text
);

create table if not exists applications (
    id            text primary key,
    user_id       text not null,
    service       text,
    district      text,
    status        text default 'started',
    current_step  int default 0,
    steps         jsonb,
    created_at    double precision
);

-- ── Enrichment (community learning) ─────────────────────────────────
create table if not exists enrichment_queue (
    id             text primary key,
    service        text,
    district       text,
    office         text,
    type           text,
    description    text,
    reporter_user_id text,
    reporters      jsonb,
    status         text default 'community-reported', -- community-reported | promoted | rejected
    confirm_count  int default 1,
    created_at     double precision,
    promoted_at    double precision,
    promoted_by    text
);

-- ── Notifications & feedback ────────────────────────────────────────
create table if not exists notifications (
    id          text primary key,
    user_id     text not null,
    title       text,
    body        text,
    read        boolean default false,
    meta        jsonb,
    delivery_key text unique,
    created_at  double precision
);

create table if not exists notification_outbox (
    id              text primary key,
    idempotency_key text not null unique,
    user_id         text not null,
    title           text,
    body            text,
    channel         text default 'in_app',
    email           text,
    meta            jsonb,
    scheduled_at    double precision,
    status          text default 'pending', -- pending | processing | sent | dead | suppressed
    attempts        int default 0,
    locked_at       double precision,
    next_attempt_at double precision,
    sent_at         double precision,
    last_error      text,
    created_at      double precision
);

create table if not exists notification_preferences (
    id                  text primary key,
    user_id             text not null unique,
    locale              text default 'en',
    timezone            text default 'Asia/Colombo',
    quiet_start_minute  int default 1320,
    quiet_end_minute    int default 420,
    channels            jsonb,
    consent             boolean default true,
    updated_at          double precision,
    created_at          double precision
);

-- Safe additive migration for deployments that already created notifications
-- before the outbox slice landed.
alter table notifications add column if not exists delivery_key text;
create unique index if not exists uq_notifications_delivery_key
    on notifications(delivery_key) where delivery_key is not null;

create table if not exists feedback (
    id          text primary key,
    user_id     text,
    service     text,
    district    text,
    office      text,
    officer     text,
    issue_type  text default 'general',   -- general | delay | officer | positive | document | fee
    rating      int,
    comment     text,
    session_id  text,
    interest_id text,
    created_at  double precision
);

-- Tracks services a citizen searched / started (feeds reminders + admin demand).
create table if not exists service_interests (
    id          text primary key,
    user_id     text not null,
    service     text not null,
    district    text,
    office      text,
    session_id  text,
    status      text default 'active',    -- active | completed | abandoned
    created_at  double precision,
    updated_at  double precision
);

create table if not exists service_reminders (
    id          text primary key,
    user_id     text not null,
    interest_id text,
    service     text not null,
    district    text,
    title       text,
    body        text,
    remind_at   double precision not null,
    channel     text default 'in_app',    -- in_app | email
    sent        boolean default false,
    feedback_collected boolean default false,
    created_at  double precision
);

-- Citizen tasks, two levels deep. A row with parent_task_id null and
-- kind='service_track' is a service the citizen is pursuing; its children are
-- the documents and steps inside it. Task events provide an append-only
-- lifecycle trail for analytics and safe worker/retry behavior.
create table if not exists citizen_tasks (
    id              text primary key,
    user_id         text not null,
    parent_task_id  text,                -- null => this row is a track
    kind            text default 'document', -- service_track | document | step | custom
    service         text,
    application_id  text,
    checklist_item  text,
    title           text not null,
    description     text,
    status          text default 'open', -- open | completed | deleted
    priority        text default 'normal',
    due_at          double precision,
    target_date     double precision,    -- when the citizen wants the track done
    lead_time_days  int,                 -- working days this item realistically needs
    prerequisite_of text,                -- the parent document this track unblocks
    position        int default 0,
    source          text default 'citizen',
    district        text,
    office          text,
    completed_at    double precision,
    created_at      double precision,
    updated_at      double precision
);

-- Additive hierarchy migration for deployments created before tracks existed.
alter table citizen_tasks add column if not exists parent_task_id text;
alter table citizen_tasks add column if not exists kind text default 'document';
alter table citizen_tasks add column if not exists prerequisite_of text;
alter table citizen_tasks add column if not exists target_date double precision;
alter table citizen_tasks add column if not exists lead_time_days int;
alter table citizen_tasks add column if not exists position int default 0;

create table if not exists task_events (
    id          text primary key,
    task_id     text not null,
    user_id     text not null,
    event_type  text not null,
    meta        jsonb,
    created_at  double precision
);

-- ── Service operations intelligence (visit timing / crowding) ───────
-- Rows seeded from config/service_operations.yaml carry source='synthetic_prior'
-- and are NOT official data. They are planning estimates that citizen-reported
-- observations progressively replace. Never present these as government facts.
create table if not exists service_operations (
    id                  text primary key,
    service             text not null,
    district            text,
    office              text,
    avg_office_minutes  double precision,
    -- The untouched seeded prior. Posterior blending anchors to this so repeated
    -- recomputes converge instead of drifting away from the baseline.
    prior_office_minutes double precision,
    p90_office_minutes  double precision,
    processing_days_min double precision,
    processing_days_max double precision,
    typical_trips       int default 1,
    counter_open        text,
    counter_close       text,
    token_cutoff        text,
    best_arrival        text,
    crowd_by_weekday    jsonb,
    seasonality         jsonb,
    online_alternative  jsonb,
    department          text,
    source              text default 'synthetic_prior', -- synthetic_prior | community_observed | official
    sample_size         int default 0,
    confidence          text default 'low',
    updated_at          double precision,
    created_at          double precision
);

create unique index if not exists uq_service_operations_scope
    on service_operations(service, coalesce(district, ''), coalesce(office, ''));

-- Additive migration for deployments created before posterior anchoring.
alter table service_operations add column if not exists prior_office_minutes double precision;

-- Append-only citizen reports of an actual office visit. Feeds the posterior
-- that upgrades service_operations from a seeded prior to observed data.
create table if not exists service_wait_observations (
    id            text primary key,
    user_id       text,
    service       text not null,
    district      text,
    office        text,
    visited_on    text,          -- ISO date of the visit
    weekday       int,           -- 0=Mon .. 6=Sun
    arrival_time  text,
    wait_minutes  int,
    trips         int,
    outcome       text,          -- completed | partial | turned_away
    source        text default 'citizen_report',
    session_id    text,
    reminder_id   text,
    created_at    double precision
);

create table if not exists analytics_events (
    id          text primary key,
    event_type  text not null,
    schema_version int default 1,
    source      text default 'product',
    user_id     text,
    session_id  text,
    request_id  text,
    idempotency_key text,
    service     text,
    district    text,
    meta        jsonb,
    created_at  double precision
);

-- ── Documents & sensitive mapping (plan §9) ─────────────────────────
create table if not exists documents (
    id          text primary key,
    user_id     text,
    service     text,
    masked_text text,
    pages       int,
    created_at  double precision
);

-- Original↔masked PII kept SEPARATE from vectors, encrypted at rest.
create table if not exists sensitive_mappings (
    id          serial primary key,
    document_id text,
    user_id     text,
    mapping     text,   -- encrypted blob
    created_at  double precision
);

-- ── Telemetry (plan-improvements W3/W8) ─────────────────────────────
create table if not exists turn_metrics (
    id           text primary key,
    user_id      text,
    session_id   text,
    route_kind   text,
    route_label  text,
    language     text,
    verdict      text,
    service      text,
    total_ms     double precision,
    timings      jsonb,
    cost_usd     double precision,
    grounded     boolean,
    ts           double precision,
    created_at   double precision
);

-- Additive analytics envelope migration for deployments created before the
-- versioned event contract. Keep this after CREATE TABLE so a fresh database
-- can apply the idempotent baseline in one pass.
alter table analytics_events add column if not exists schema_version int default 1;
alter table analytics_events add column if not exists source text default 'legacy';
alter table analytics_events add column if not exists user_id text;
alter table analytics_events add column if not exists session_id text;
alter table analytics_events add column if not exists request_id text;
alter table analytics_events add column if not exists idempotency_key text;
create unique index if not exists uq_analytics_events_idempotency
    on analytics_events(idempotency_key) where idempotency_key is not null;

create table if not exists error_log (
    id           text primary key,
    where_at     text,
    message      text,
    request_id   text,
    ts           double precision,
    created_at   double precision
);

create index if not exists idx_metrics_ts      on turn_metrics(ts);
create index if not exists idx_errlog_ts        on error_log(ts);
create index if not exists idx_turns_session   on st_turns(session_id);
create index if not exists idx_facts_user       on mem_facts(user_id);
create index if not exists idx_memory_preferences_user on memory_preferences(user_id);
create index if not exists idx_apps_user        on applications(user_id);
create index if not exists idx_enrich_status    on enrichment_queue(status);
create index if not exists idx_notif_user       on notifications(user_id);
create index if not exists idx_outbox_due        on notification_outbox(status, next_attempt_at);
create index if not exists idx_notification_preferences_user on notification_preferences(user_id);
create index if not exists idx_events_service   on analytics_events(service);
create index if not exists idx_events_type_time on analytics_events(event_type, created_at);
create index if not exists idx_events_user_time on analytics_events(user_id, created_at);
create index if not exists idx_feedback_service on feedback(service);
create index if not exists idx_interests_user   on service_interests(user_id);
create index if not exists idx_reminders_due    on service_reminders(remind_at);
create index if not exists idx_tasks_user_status on citizen_tasks(user_id, status);
create index if not exists idx_tasks_parent on citizen_tasks(parent_task_id, status);
create index if not exists idx_tasks_user_kind on citizen_tasks(user_id, kind, status);
create index if not exists idx_task_events_task on task_events(task_id, created_at);
create index if not exists idx_service_ops_service on service_operations(service);
create index if not exists idx_wait_obs_scope on service_wait_observations(service, district);

-- Per-user personalization profile (device id, optional KYC-claimed name/district).
create table if not exists user_profiles (
    id           text primary key,
    user_id      text not null unique,
    display_name text default '',
    verified     boolean default false,
    district     text default '',
    created_at   double precision,
    claimed_at   double precision
);
create index if not exists idx_profiles_user on user_profiles(user_id);
