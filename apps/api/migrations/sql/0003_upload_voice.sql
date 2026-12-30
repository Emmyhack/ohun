-- Phase 2: tie every uploaded file to its voice, so deleting a voice can find and erase all of its audio.
alter table app.uploads add column voice_id uuid references app.voices(id) on delete set null;
alter table app.uploads add column content_type text;
create index on app.uploads (voice_id) where voice_id is not null;
create index on app.uploads (expires_at) where expires_at is not null;
create index on app.consents (voice_id, created_at desc);
