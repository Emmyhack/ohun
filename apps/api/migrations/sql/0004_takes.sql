create index on app.takes (segment_id, created_at desc);
create index on app.segments (project_id, position);
create index jobs_payload_segment on app.jobs ((payload->>'segment_id')) where kind = 'tts_segment';
create index jobs_payload_voice on app.jobs ((payload->>'voice_id'));
