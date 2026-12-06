"""Create the database, apply schema.sql, and report what is in it.

    from backend.db import schema
    dsn = schema.sync_dsn(settings.database_url)
    schema.ensure_database(dsn)     # CREATE DATABASE if it is missing
    schema.apply(dsn)               # safe to run again, see schema.sql
    schema.describe(dsn)            # tables, row counts, indexes, pgvector version

Sync psycopg on purpose: these are one-off admin steps. The app's async pool
(SQLAlchemy 2 + asyncpg) is in session.py and reuses the same DF_DATABASE_URL.
"""

from dataclasses import dataclass, field
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

SCHEMA_SQL = Path(__file__).with_name("schema.sql")
SCHEMA_VERSION = 3  # 2: task table (week 3); 3: voice_note, transcript, lead, run_event
TABLES = (
    "inventory",
    "market_listings",
    "task",
    "voice_note",
    "transcript",
    "lead",
    "run_event",
    "schema_version",
)
CONNECT_TIMEOUT_S = 3


class DatabaseError(Exception):
    """Postgres is unreachable or refused a step. The message says what to do next."""


def sync_dsn(url: str) -> str:
    """`postgresql+asyncpg://...` (SQLAlchemy style, what .env holds) -> plain libpq URL."""
    scheme, sep, rest = url.partition("://")
    if not sep or not scheme.startswith("postgresql"):
        raise DatabaseError(f"DF_DATABASE_URL must start with postgresql://, got '{scheme}://'")
    return f"postgresql://{rest}"


def with_database(dsn: str, dbname: str) -> str:
    """The same connection string pointing at another database."""
    return make_conninfo(dsn, dbname=dbname)


def connect(dsn: str) -> psycopg.Connection:
    """A psycopg connection (autocommit) or a DatabaseError that says what to do."""
    try:
        return psycopg.connect(dsn, connect_timeout=CONNECT_TIMEOUT_S, autocommit=True)
    except psycopg.OperationalError as e:
        host = conninfo_to_dict(dsn).get("host", "localhost")
        raise DatabaseError(
            f"can't reach PostgreSQL at {host}: {str(e).strip().splitlines()[0]}. "
            "Start the PostgreSQL 17 service, or `docker compose up -d` in this folder and "
            "point DF_DATABASE_URL at port 5433."
        ) from e


def ensure_database(dsn: str) -> bool:
    """Create the target database if missing. Returns True when it had to create it."""
    name = conninfo_to_dict(dsn).get("dbname") or "postgres"
    with connect(with_database(dsn, "postgres")) as conn:
        exists = conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,)).fetchone()
        if exists:
            return False
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        return True


def drop_database(dsn: str) -> None:
    """Only for throwaway test databases; refuses anything not named *_test_*."""
    name = conninfo_to_dict(dsn).get("dbname") or ""
    if "_test_" not in name:
        raise DatabaseError(f"refusing to drop '{name}': only *_test_* databases can be dropped")
    with connect(with_database(dsn, "postgres")) as conn:
        conn.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
        )


def apply(dsn: str) -> None:
    """Run schema.sql (idempotent) on the database at `dsn`."""
    with connect(dsn) as conn:
        try:
            # no parameters -> psycopg sends it as one simple query, so DO $$ blocks work
            conn.execute(SCHEMA_SQL.read_text(encoding="utf-8"))
        except psycopg.errors.FeatureNotSupported as e:
            raise DatabaseError(f"{e}. Is the pgvector extension installed for PG 17?") from e
        except psycopg.errors.RaiseException as e:  # the enum label check in schema.sql
            hint = e.diag.message_hint or ""
            raise DatabaseError(f"{e.diag.message_primary}. {hint}") from e


@dataclass
class DbInfo:
    """Server version, pgvector, schema version and row counts."""

    server_version: str
    pgvector: str | None
    schema_version: int | None
    rows: dict[str, int] = field(default_factory=dict)
    indexes: dict[str, list[str]] = field(default_factory=dict)  # table -> index names


def describe(dsn: str) -> DbInfo:
    """Read DbInfo from a live database."""
    with connect(dsn) as conn:
        version = conn.execute("SHOW server_version").fetchone()[0]
        vec = conn.execute(
            "SELECT extversion FROM pg_extension WHERE extname = 'vector'"
        ).fetchone()
        present = {
            r[0]
            for r in conn.execute(
                "SELECT tablename FROM pg_tables "
                "WHERE schemaname = 'public' AND tablename = ANY(%s)",
                (list(TABLES),),
            )
        }
        rows = {
            t: conn.execute(
                sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(t))
            ).fetchone()[0]
            for t in TABLES
            if t in present
        }
        indexes: dict[str, list[str]] = {}
        for table, index in conn.execute(
            "SELECT tablename, indexname FROM pg_indexes WHERE schemaname = 'public' "
            "AND tablename = ANY(%s) ORDER BY tablename, indexname",
            (list(TABLES),),
        ):
            indexes.setdefault(table, []).append(index)
        sv = None
        if "schema_version" in present:
            sv = conn.execute("SELECT max(version) FROM schema_version").fetchone()[0]
    return DbInfo(version, vec[0] if vec else None, sv, rows, indexes)


def probe(url: str) -> dict:
    """For /api/system/database: never raises, answers within CONNECT_TIMEOUT_S."""
    try:
        info = describe(sync_dsn(url))
    except DatabaseError as e:
        return {"reachable": False, "error": str(e)}
    return {
        "reachable": True,
        "server_version": info.server_version,
        "pgvector": info.pgvector,
        "schema_version": info.schema_version,
        "schema_current": info.schema_version == SCHEMA_VERSION,
        "rows": info.rows,
    }


def main() -> int:
    """`uv run python -m backend.db.schema`: create + apply on DF_DATABASE_URL, show the result."""
    from backend.core.config import get_settings  # only the command line needs settings

    dsn = sync_dsn(get_settings().database_url)
    print("database:", dsn.split("@")[-1])  # host/db only, never the password
    try:
        if ensure_database(dsn):
            print("  created the database")
        apply(dsn)
        info = describe(dsn)
    except DatabaseError as e:
        print(f"  FAILED: {e}")
        return 1
    print(
        f"  PostgreSQL {info.server_version}, pgvector {info.pgvector}, "
        f"schema v{info.schema_version}"
    )
    for table, rows in info.rows.items():
        print(f"  {table:<16} {rows:>6} rows   indexes: {', '.join(info.indexes.get(table, []))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
