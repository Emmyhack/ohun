-- Section 9: each worker has its own token, stored hashed, scoped to one engine, easy to rotate.
create table app.worker_tokens (
  id uuid primary key default gen_random_uuid(),
  engine app.engine_key not null,
  label text not null,
  token_sha256 text not null unique,
  created_at timestamptz not null default now(),
  revoked_at timestamptz
);
