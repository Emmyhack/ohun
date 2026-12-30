"""Hashed per-worker tokens, scoped to one engine (section 9)."""

from alembic import op

from migrations.sqlfile import run_sql_file

revision = "0002"
down_revision = "0001"


def upgrade() -> None:
    run_sql_file("0002_worker_tokens.sql")


def downgrade() -> None:
    op.execute("drop table app.worker_tokens")
