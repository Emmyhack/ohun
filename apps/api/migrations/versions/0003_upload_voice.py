"""Uploads remember their voice and declared type (phase 2)."""

from alembic import op

from migrations.sqlfile import run_sql_file

revision = "0003"
down_revision = "0002"


def upgrade() -> None:
    run_sql_file("0003_upload_voice.sql")


def downgrade() -> None:
    op.execute("alter table app.uploads drop column voice_id, drop column content_type")
