-- NovaEnterprise Intelligence Platform - PostgreSQL / Supabase schema
-- Run in the Supabase SQL editor (or psql) BEFORE rls_policies.sql and seed.sql.
-- The SQLAlchemy models (backend/app/models/entities.py) mirror these tables so the
-- same code runs on SQLite (demo) and Postgres (production).

create extension if not exists "pgcrypto";

create table if not exists profiles (
  id          uuid primary key default gen_random_uuid(),
  email       text unique not null,
  full_name   text not null,
  role        text not null default 'analyst' check (role in ('admin','analyst','viewer')),
  department  text,
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);

create table if not exists teams (
  id                text primary key,
  name              text unique not null,
  lead_employee_id  text,
  member_count      integer not null default 0,
  focus             text not null default '',
  created_at        timestamptz not null default now(),
  updated_at        timestamptz not null default now()
);

create table if not exists employees (
  id          text primary key,
  name        text not null,
  title       text not null default '',
  team_id     text references teams(id),
  email       text not null default '',
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);

create table if not exists customers (
  id          text primary key,
  name        text not null,
  industry    text not null default '',
  tier        text not null default 'mid_market' check (tier in ('enterprise','mid_market','smb')),
  region      text not null default 'EU',
  arr         numeric(14,2) not null default 0,
  status      text not null default 'active',
  since       timestamptz,
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);

create table if not exists services (
  id              text primary key,
  name            text unique not null,
  slug            text unique not null,
  description     text not null default '',
  tier            text not null default 'standard' check (tier in ('critical','important','standard')),
  owning_team_id  text references teams(id),
  status          text not null default 'operational',
  created_at      timestamptz not null default now(),
  updated_at      timestamptz not null default now()
);

create table if not exists customer_services (
  customer_id text references customers(id) on delete cascade,
  service_id  text references services(id) on delete cascade,
  primary key (customer_id, service_id)
);

create table if not exists projects (
  id           text primary key,
  name         text not null,
  status       text not null default 'active',
  team_id      text references teams(id),
  service_ids  jsonb not null default '[]',
  start_date   timestamptz,
  target_date  timestamptz,
  summary      text not null default '',
  created_at   timestamptz not null default now(),
  updated_at   timestamptz not null default now()
);

create table if not exists incidents (
  id               text primary key,
  incident_number  text unique not null,
  title            text not null,
  severity         text not null default 'sev3' check (severity in ('sev1','sev2','sev3','sev4')),
  service_id       text not null references services(id),
  started_at       timestamptz not null,
  resolved_at      timestamptz,
  root_cause       text not null default '',
  impact_summary   text not null default '',
  status           text not null default 'resolved',
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now()
);
create index if not exists idx_incidents_service_started on incidents(service_id, started_at);

create table if not exists incident_customers (
  incident_id     text references incidents(id) on delete cascade,
  customer_id     text references customers(id) on delete cascade,
  impact_minutes  integer not null default 0,
  primary key (incident_id, customer_id)
);

create table if not exists tickets (
  id             text primary key,
  ticket_number  text unique not null,
  customer_id    text not null references customers(id),
  service_id     text references services(id),
  incident_id    text references incidents(id),
  subject        text not null,
  status         text not null default 'open',
  created_at     timestamptz not null default now(),
  updated_at     timestamptz not null default now()
);

create table if not exists decisions (
  id               text primary key,
  decision_number  text unique not null,
  title            text not null,
  status           text not null default 'accepted' check (status in ('proposed','accepted','superseded')),
  decided_at       timestamptz,
  summary          text not null default '',
  rationale        text not null default '',
  owner_team_id    text references teams(id),
  document_slug    text,
  service_ids      jsonb not null default '[]',
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now()
);

create table if not exists decision_incidents (
  decision_id text references decisions(id) on delete cascade,
  incident_id text references incidents(id) on delete cascade,
  primary key (decision_id, incident_id)
);

create table if not exists documents (
  id                 uuid primary key default gen_random_uuid(),
  slug               text unique not null,
  title              text not null,
  doc_type           text not null default 'other',
  source             text not null default 'upload',
  owner_team         text,
  content            text not null,
  chunk_count        integer not null default 0,
  status             text not null default 'processing',
  injection_flagged  boolean not null default false,
  entities           jsonb not null default '[]',
  relationships      jsonb not null default '[]',
  created_at         timestamptz not null default now(),
  updated_at         timestamptz not null default now()
);

create table if not exists document_chunks (
  id           text primary key,
  document_id  uuid not null references documents(id) on delete cascade,
  index        integer not null default 0,
  heading      text not null default '',
  text         text not null,
  token_count  integer not null default 0,
  created_at   timestamptz not null default now()
);
create index if not exists idx_document_chunks_document on document_chunks(document_id);

create table if not exists research_sessions (
  id               uuid primary key default gen_random_uuid(),
  user_id          uuid not null,
  conversation_id  text,
  question         text not null,
  status           text not null default 'running',
  complexity       text,
  strategies_used  jsonb not null default '[]',
  confidence       double precision,
  current_node     text,
  state            jsonb not null default '{}',
  answer_text      text,
  rating           integer,
  feedback         text,
  finished_at      timestamptz,
  duration_ms      integer,
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now()
);
create index if not exists idx_research_sessions_user on research_sessions(user_id, created_at desc);

create table if not exists research_queries (
  id              uuid primary key default gen_random_uuid(),
  session_id      uuid not null references research_sessions(id) on delete cascade,
  subquestion_id  text,
  strategy        text not null,
  query_text      text not null,
  result_count    integer not null default 0,
  duration_ms     integer not null default 0,
  error           text,
  created_at      timestamptz not null default now()
);

create table if not exists workflow_events (
  id           uuid primary key default gen_random_uuid(),
  workflow_id  uuid not null,
  session_id   uuid,
  event_type   text not null,
  node         text,
  tool         text,
  message      text not null default '',
  duration_ms  integer,
  payload      jsonb not null default '{}',
  created_at   timestamptz not null default now()
);
create index if not exists idx_workflow_events_session on workflow_events(session_id, created_at);

create table if not exists approval_requests (
  id             uuid primary key default gen_random_uuid(),
  action         text not null,
  payload        jsonb not null default '{}',
  reason         text not null default '',
  requested_by   text not null default '',
  status         text not null default 'pending' check (status in ('pending','approved','rejected')),
  decided_by     text,
  decision_note  text,
  decided_at     timestamptz,
  created_at     timestamptz not null default now(),
  updated_at     timestamptz not null default now()
);

create table if not exists user_memory (
  id          uuid primary key default gen_random_uuid(),
  user_id     uuid not null,
  scope       text not null default 'user',
  content     text not null,
  meta        jsonb not null default '{}',
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);
create index if not exists idx_user_memory_user on user_memory(user_id);

create table if not exists organizational_memory (
  id          uuid primary key default gen_random_uuid(),
  topic       text not null,
  content     text not null,
  tags        jsonb not null default '[]',
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);

create table if not exists audit_logs (
  id             uuid primary key default gen_random_uuid(),
  actor          text not null,
  actor_type     text not null default 'user',
  action         text not null,
  resource_type  text not null default '',
  resource_id    text,
  details        jsonb not null default '{}',
  request_id     text,
  created_at     timestamptz not null default now()
);
create index if not exists idx_audit_logs_created on audit_logs(created_at desc);

-- updated_at trigger
create or replace function set_updated_at() returns trigger language plpgsql as $$
begin new.updated_at = now(); return new; end $$;

do $$
declare t text;
begin
  for t in select unnest(array['profiles','teams','employees','customers','services','projects','incidents',
                               'tickets','decisions','documents','research_sessions','approval_requests',
                               'user_memory','organizational_memory'])
  loop
    execute format('drop trigger if exists trg_%s_updated on %s', t, t);
    execute format('create trigger trg_%s_updated before update on %s for each row execute function set_updated_at()', t, t);
  end loop;
end $$;
