-- Purawasi relational schema (plan §8.2). Apply to Supabase/PostgreSQL.
-- The app also runs with an in-memory store when DATABASE_URL is unset.

create extension if not exists vector;

-- ── Sessions & memory ───────────────────────────────────────────────
create table if not exists chat_sessions (
    id           text primary key,
    user_id      text not null,
    title        text default 'New conversation',
    kind         text default 'text',          -- text | voice
    turn_count   int  default 0,
    created_at   double precision
);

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

-- ── Domain ──────────────────────────────────────────────────────────
create table if not exists citizens (
    id          text primary key,
    user_id     text unique,
    name        text,
    district    text,
    email       text,
    created_at  double precision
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
    created_at  double precision
);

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

create table if not exists analytics_events (
    id          text primary key,
    event_type  text,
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
create index if not exists idx_apps_user        on applications(user_id);
create index if not exists idx_enrich_status    on enrichment_queue(status);
create index if not exists idx_notif_user       on notifications(user_id);
create index if not exists idx_events_service   on analytics_events(service);
create index if not exists idx_feedback_service on feedback(service);
create index if not exists idx_interests_user   on service_interests(user_id);
create index if not exists idx_reminders_due    on service_reminders(remind_at);
