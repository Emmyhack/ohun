"""Schema from llm.txt section 6."""

from alembic import op

from migrations.sqlfile import run_sql_file

revision = "0001"
down_revision = None


def upgrade() -> None:
    run_sql_file("0001_schema.sql")


def downgrade() -> None:
    op.execute("drop schema app cascade")
