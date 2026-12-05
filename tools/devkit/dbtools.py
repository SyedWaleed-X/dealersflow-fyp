"""Back up the database, and move data out of the built-in one after installing PostgreSQL.

    tools\\py.bat -m tools.devkit.dbtools backup   # pg_dump of RUN_ME's database -> .backups/
    tools\\py.bat -m tools.devkit.dbtools copy     # built-in (.pgdata) rows -> RUN_ME's database

(`uv run python -m tools.devkit.dbtools ...` from the repo root does the same.) The pg_dump and
pg_restore programs come from the `pgembed` package, so nothing needs installing. `copy` refuses
when the target already has rows in any of our tables, so it can never overwrite real data.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from . import database

BACKUP_DIR = database.ROOT / ".backups"
LAST_SOURCE = database.ROOT / ".data" / "database_source.txt"
# rows written by schema.sql itself, present in every database; never copied
SKIP_TABLES = ("schema_version",)


class DbToolError(RuntimeError):
    """A backup or copy step failed. The message says what to do."""


def pg_bin(name: str) -> Path:
    import pgembed

    suffix = ".exe" if sys.platform == "win32" else ""
    exe = Path(pgembed.__file__).parent / "pginstall" / "bin" / (name + suffix)
    if not exe.is_file():
        raise DbToolError(f"{name} not found inside the pgembed package ({exe})")
    return exe


def libpq(url: str) -> str:
    """postgresql+asyncpg://... (what DF_DATABASE_URL holds) -> postgresql://... for pg_dump."""
    return "postgresql://" + url.partition("://")[2]


def row_counts(url: str) -> dict[str, int]:
    """Rows in each of our public tables (not schema_version). {} if none exist yet."""
    import psycopg
    from psycopg import sql

    COUNT = sql.SQL("SELECT count(*) FROM {}")
    with psycopg.connect(libpq(url), connect_timeout=3, autocommit=True) as conn:
        tables = [
            r[0]
            for r in conn.execute(
                "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename"
            )
            if r[0] not in SKIP_TABLES
        ]
        return {t: conn.execute(COUNT.format(sql.Identifier(t))).fetchone()[0] for t in tables}


def builtin_url() -> str:
    return database.to_app_url(database.start_embedded())


def needs_copy_warning(previous: str | None, current: str, builtin_has_files: bool) -> bool:
    """True when RUN_ME moved off the built-in database and data may be left behind there."""
    return previous == "built-in" and current != "built-in" and builtin_has_files


def remember_source(source: str) -> str | None:
    """Store which database RUN_ME picked; returns the previous one (None the first time)."""
    previous = LAST_SOURCE.read_text(encoding="utf-8").strip() if LAST_SOURCE.is_file() else None
    LAST_SOURCE.parent.mkdir(parents=True, exist_ok=True)
    LAST_SOURCE.write_text(source, encoding="utf-8")
    return previous or None


def backup(url: str, label: str) -> Path:
    BACKUP_DIR.mkdir(exist_ok=True)
    out = BACKUP_DIR / f"{database.DB_NAME}_{label}_{datetime.now():%Y%m%d_%H%M%S}.dump"
    done = subprocess.run(
        [str(pg_bin("pg_dump")), "--format=custom", f"--file={out}", libpq(url)],
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode != 0:
        out.unlink(missing_ok=True)
        raise DbToolError(f"pg_dump failed: {done.stderr.strip()[:300]}")
    return out


def copy(source_url: str, target_url: str) -> dict[str, int]:
    """Copy every row of our tables from source to target. The target must have the same
    schema applied (RUN_ME does that) and no rows yet."""
    if libpq(source_url) == libpq(target_url):
        raise DbToolError("source and target are the same database")
    source_rows = row_counts(source_url)
    if not any(source_rows.values()):
        raise DbToolError("the built-in database has no rows to copy")
    filled = {t: n for t, n in row_counts(target_url).items() if n}
    if filled:
        raise DbToolError(
            f"the target already has data ({filled}); refusing to mix. "
            "Back it up and empty it first."
        )
    dump = BACKUP_DIR / f"copy_{datetime.now():%Y%m%d_%H%M%S}.dump"
    BACKUP_DIR.mkdir(exist_ok=True)
    steps = [
        [str(pg_bin("pg_dump")), "--format=custom", "--data-only", f"--file={dump}"]
        + [f"--exclude-table-data={t}" for t in SKIP_TABLES]
        + [libpq(source_url)],
        [
            str(pg_bin("pg_restore")),
            "--data-only",
            "--no-owner",
            "--single-transaction",
            f"--dbname={libpq(target_url)}",
            str(dump),
        ],
    ]
    for cmd in steps:
        done = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if done.returncode != 0:
            raise DbToolError(f"{Path(cmd[0]).stem} failed: {done.stderr.strip()[:300]}")
    return {t: n for t, n in row_counts(target_url).items() if n}


def current_url() -> database.Database:
    """The database RUN_ME would use right now (same rules), with the schema already applied."""
    return database.choose(database.ROOT)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="dbtools", description=__doc__.split("\n\n")[0])
    ap.add_argument("action", choices=["backup", "copy"])
    args = ap.parse_args(argv)
    try:
        db = current_url()
        if args.action == "backup":
            print(f"backup written: {backup(db.url, db.source)}")
            return 0
        if db.source == "built-in":
            raise DbToolError("RUN_ME is using the built-in database itself; nothing to copy to")
        rows = copy(builtin_url(), db.url)
        print(f"copied into {db.source} ({db.url.split('@')[-1]}): {rows}")
        return 0
    except DbToolError as e:
        print(f"[dbtools] {e}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
