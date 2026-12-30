-- Copied verbatim from llm.txt section 6 (Claiming a job).
with next as (
  select id from app.jobs
  where engine = $1
    and attempts < max_attempts
    and ((status = 'queued' and run_after <= now())
      or (status = 'running' and lease_until < now()))
  order by priority desc, created_at
  for update skip locked
  limit 1
)
update app.jobs j
set status = 'running', attempts = attempts + 1,
    lease_token = gen_random_uuid(), lease_until = now() + interval '90 seconds'
from next where j.id = next.id
returning j.id, j.kind, j.payload, j.attempts, j.lease_token;
