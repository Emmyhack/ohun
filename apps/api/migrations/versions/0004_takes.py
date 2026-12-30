"""Indexes for lines, takes and the jobs that belong to them (phase 3)."""

from alembic import op

from migrations.sqlfile import run_sql_file

revision = "0004"
down_revision = "0003"


def upgrade() -> None:
    run_sql_file("0004_takes.sql")


def downgrade() -> None:
    op.execute("drop index app.jobs_payload_segment; drop index app.jobs_payload_voice")
