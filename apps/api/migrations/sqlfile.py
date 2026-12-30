"""Run a whole .sql file through asyncpg's simple query protocol, which accepts many statements."""

from pathlib import Path

from alembic import op
from sqlalchemy.util import await_only

SQL_DIR = Path(__file__).resolve().parent / "sql"


def run_sql_file(name: str) -> None:
    raw = op.get_bind().connection.dbapi_connection.driver_connection  # the asyncpg connection
    await_only(raw.execute((SQL_DIR / name).read_text()))
