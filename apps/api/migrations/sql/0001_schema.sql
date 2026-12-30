-- Copied verbatim from llm.txt section 6. Do not edit; add a new migration instead.
create schema if not exists app;

create type app.voice_status as enum ('draft','verifying','ready','rejected','deleting');
create type app.style_key    as enum ('natural','calm','excited','story','sales','serious');
create type app.job_kind     as enum ('voice_verify','tts_segment','revoice','export','voice_delete');
create type app.job_status   as enum ('queued','running','succeeded','failed','cancelled');
create type app.engine_key   as enum ('qwen','seedvc','naija','media');

create table app.voices (
  id uuid primary key default gen_random_uuid(),
  owner_id text not null,
  name text not null check (char_length(name) between 1 and 60),
  language text not null default 'en',
  status app.voice_status not null default 'draft',
  reject_reason text,
  created_at timestamptz not null default now(),
  deleted_at timestamptz
);
create index on app.voices (owner_id) where deleted_at is null;

create table app.uploads (
  id uuid primary key default gen_random_uuid(),
  owner_id text not null,
  purpose text not null check (purpose in ('sample','consent','revoice_source','verify')),
  object_key text not null unique,
  bytes bigint,
  confirmed_at timestamptz,
  expires_at timestamptz,
  created_at timestamptz not null default now()
);

create table app.voice_samples (
  id uuid primary key default gen_random_uuid(),
  voice_id uuid not null references app.voices(id) on delete cascade,
  style app.style_key not null,
  object_key text not null,
  transcript text not null,
  duration_ms integer not null check (duration_ms between 3000 and 30000),
  snr_db real,
  created_at timestamptz not null default now(),
  unique (voice_id, style)
);

create table app.consents (
  id uuid primary key default gen_random_uuid(),
  voice_id uuid references app.voices(id) on delete set null,
  owner_id text not null,
  phrase text not null,
  policy_version text not null,
  expires_at timestamptz not null,
  object_key text,
  transcript_score real,
  speaker_score real,
  passed boolean,
  revoked_at timestamptz,
  created_at timestamptz not null default now()
);

create table app.projects (
  id uuid primary key default gen_random_uuid(),
  owner_id text not null,
  voice_id uuid references app.voices(id) on delete set null,
  title text not null default 'Untitled voiceover',
  language text not null default 'en',
  engine app.engine_key not null default 'qwen',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index on app.projects (owner_id, updated_at desc);

create table app.segments (
  id uuid primary key default gen_random_uuid(),
  project_id uuid not null references app.projects(id) on delete cascade,
  position integer not null,
  text text not null check (char_length(text) between 1 and 300),
  style app.style_key not null default 'natural',
  pause_after_ms integer not null default 250 check (pause_after_ms between 0 and 5000),
  active_take_id uuid,
  constraint segments_position_unique unique (project_id, position) deferrable initially deferred
);

create table app.jobs (
  id uuid primary key default gen_random_uuid(),
  owner_id text not null,
  kind app.job_kind not null,
  engine app.engine_key not null,
  status app.job_status not null default 'queued',
  payload jsonb not null,
  result jsonb,
  error_code text,
  idempotency_key text not null,
  attempts smallint not null default 0,
  max_attempts smallint not null default 3,
  priority smallint not null default 0,
  run_after timestamptz not null default now(),
  lease_token uuid,
  lease_until timestamptz,
  created_at timestamptz not null default now(),
  finished_at timestamptz,
  unique (owner_id, idempotency_key)
);
create index jobs_claim on app.jobs (engine, priority desc, created_at)
  where status in ('queued','running');

create table app.takes (
  id uuid primary key default gen_random_uuid(),
  segment_id uuid not null references app.segments(id) on delete cascade,
  job_id uuid not null unique references app.jobs(id),
  text_snapshot text not null,
  style app.style_key not null,
  seed bigint not null,
  object_key text not null,
  duration_ms integer not null,
  words jsonb,
  word_error_rate real,
  needs_review boolean not null default false,
  created_at timestamptz not null default now()
);
alter table app.segments
  add foreign key (active_take_id) references app.takes(id) on delete set null;

create table app.pronunciations (
  id uuid primary key default gen_random_uuid(),
  owner_id text not null,
  term text not null,
  say_as text not null,
  language text not null default 'en'
);
create unique index on app.pronunciations (owner_id, language, lower(term));

create table app.renders (
  id uuid primary key default gen_random_uuid(),
  owner_id text not null,
  project_id uuid references app.projects(id) on delete cascade,
  job_id uuid not null unique references app.jobs(id),
  kind text not null check (kind in ('script','revoice')),
  wav_key text,
  mp3_key text,
  srt_key text,
  duration_ms integer,
  watermark_ok boolean not null default false,
  created_at timestamptz not null default now()
);

create table app.credit_ledger (
  id bigint generated always as identity primary key,
  owner_id text not null,
  delta_ms bigint not null check (delta_ms <> 0),
  reason text not null check (reason in ('grant','purchase','reserve','release','refund')),
  job_id uuid references app.jobs(id),
  external_ref text unique,
  created_at timestamptz not null default now(),
  unique (job_id, reason)
);
create index on app.credit_ledger (owner_id);

create table app.audit_log (
  id bigint generated always as identity primary key,
  actor_id text not null,
  action text not null,
  subject_id uuid,
  meta jsonb not null default '{}',
  created_at timestamptz not null default now()
);
