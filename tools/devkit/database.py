"""PostgreSQL + pgvector on any PC with zero setup: use what is there, else start the built-in one.

The launcher calls `prepare(folder)` for week folders that have `backend/db/schema.py`. The first
option that works wins, and its URL is exported as DF_DATABASE_URL for the API, pytest and smoke:

  1. DF_DATABASE_URL you set yourself (environment or a .env file): used as it is, never replaced.
  2. A PostgreSQL already listening on localhost:5432 that accepts postgres/postgres and has the
     pgvector extension (Waleed's PC, or anyone who installed it). `DF_NATIVE_DB=off` skips it.
  3. The built-in PostgreSQL 17 + pgvector from the `pgembed` package: no installer, no admin
     rights, no Docker. Data lives in <repo>/.pgdata (shared by every week, gitignored); it starts
     here and stops when the launcher exits (atexit; a killed window is recovered next start).

Then the folder's schema is applied (idempotent), so the app always finds its tables.
"""

from __future__ import annotations

import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EMBEDDED_DIR = ROOT / ".pgdata"
NATIVE_URL = "postgresql://postgres:postgres@localhost:5432/postgres"
DB_NAME = "dealersflow_fyp"
_server = None  # keeps the embedded server alive for the launcher's lifetime


@dataclass
class Database:
    url: str  # SQLAlchemy style, what DF_DATABASE_URL holds
    source: str  # "yours", "native", "built-in"
    note: str


def _say(msg: str) -> None:
    print(f"[devkit] {msg}", flush=True)


def explicit_url(folder: Path) -> str | None:
    """DF_DATABASE_URL from the environment, else from the folder or root .env (folder wins)."""
    if os.environ.get("DF_DATABASE_URL"):
        return os.environ["DF_DATABASE_URL"]
    for env_file in (folder / ".env", ROOT / ".env"):
        if env_file.is_file():
            for line in env_file.read_text(encoding="utf-8").splitlines():
                key, sep, value = line.strip().partition("=")
                if sep and key.strip() == "DF_DATABASE_URL" and value.strip():
                    return value.strip().strip('"').strip("'")
    return None


def native_ready(url: str = NATIVE_URL) -> bool:
    """A local PostgreSQL we can log in to, with pgvector available to install."""
    import psycopg  # the root env always has it

    try:
        with psycopg.connect(url, connect_timeout=2, autocommit=True) as conn:
            row = conn.execute(
                "SELECT 1 FROM pg_available_extensions WHERE name = 'vector'"
            ).fetchone()
    except psycopg.Error:
        return False
    return row is not None


def forget_dead_handles() -> None:
    """Drop launchers that died without saying goodbye (window closed with X) from pgembed's list.

    pgembed stops the server when the last process using it exits. A hard-killed launcher never
    removes itself, so without this the server would never be stopped cleanly again.
    """
    import json

    import psutil  # comes with pgembed

    handles = EMBEDDED_DIR / ".handle_pids.json"
    if not handles.is_file():
        return
    try:
        pids = json.loads(handles.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return  # pgembed rewrites it; never block a start over this file
    alive = [pid for pid in pids if psutil.pid_exists(pid)]
    if alive != pids:
        handles.write_text(json.dumps(alive), encoding="utf-8")


def start_embedded() -> str:
    """Start (or join) the built-in server; returns its libpq URL for the postgres database."""
    global _server
    import pgembed  # imported only when needed: first start runs initdb (~5 s)

    EMBEDDED_DIR.mkdir(exist_ok=True)
    forget_dead_handles()
    _server = pgembed.get_server(str(EMBEDDED_DIR))
    return _server.get_uri()


def to_app_url(libpq_url: str) -> str:
    """postgresql://user:pw@host:port/x -> postgresql+asyncpg://user:pw@host:port/dealersflow_fyp"""
    from psycopg.conninfo import conninfo_to_dict

    d = conninfo_to_dict(libpq_url)
    auth = d.get("user", "postgres") + (f":{d['password']}" if d.get("password") else "")
    return (
        f"postgresql+asyncpg://{auth}@{d.get('host', '127.0.0.1')}:{d.get('port', 5432)}/{DB_NAME}"
    )


def choose(folder: Path) -> Database:
    if url := explicit_url(folder):
        return Database(url, "yours", "DF_DATABASE_URL from your environment / .env")
    # DF_NATIVE_DB=off pretends there is no local PostgreSQL (the laptop path, like DF_GPU=off)
    if os.environ.get("DF_NATIVE_DB", "").lower() != "off" and native_ready():
        return Database(to_app_url(NATIVE_URL), "native", "PostgreSQL on localhost:5432")
    try:
        libpq = start_embedded()
    except (ImportError, OSError, RuntimeError, subprocess.CalledProcessError) as e:
        raise SystemExit(
            f"[devkit] could not start the built-in PostgreSQL ({e}). Run RUN_ME again; if it "
            "repeats, install PostgreSQL 17 + pgvector or set DF_DATABASE_URL in .env."
        ) from e
    return Database(to_app_url(libpq), "built-in", f"built-in PostgreSQL in {EMBEDDED_DIR.name}/")


def prepare(folder: Path, interactive: bool = False) -> Database | None:
    """Pick a database, export it to child processes, apply the schema. None = folder has no DB.

    If the pick moved off the built-in database since last time (PostgreSQL was installed), the
    old rows are still in .pgdata: say so, and when `interactive` offer to copy them across.
    """
    if not (folder / "backend" / "db" / "schema.py").is_file():
        return None
    db = choose(folder)
    os.environ["DF_DATABASE_URL"] = db.url
    host = db.url.split("@")[-1]  # host:port/db only, never a password
    _say(f"database: {db.source} -> {host}  ({db.note})")
    applied = subprocess.run(
        [sys.executable, "-B", "-m", "backend.db.schema"],
        cwd=folder,
        capture_output=True,
        text=True,
        check=False,
    )
    if applied.returncode != 0:
        _say("  schema could not be applied:\n" + (applied.stdout + applied.stderr).strip())
    from . import dbtools

    if os.environ.get("DF_NATIVE_DB", "").lower() == "off":
        return db  # a forced laptop-path test run, not a real switch: don't remember it
    previous = dbtools.remember_source(db.source)
    if dbtools.needs_copy_warning(previous, db.source, (EMBEDDED_DIR / "PG_VERSION").is_file()):
        offer_copy(db, interactive)
    return db


def offer_copy(db: Database, interactive: bool) -> None:
    from . import dbtools

    _say(
        f"  NOTE: you used the built-in database before, now RUN_ME uses {db.source}. Your old "
        "data is still in .pgdata and is NOT here yet. To copy it, in the project folder run: "
        "tools\\py.bat -m tools.devkit.dbtools copy"
    )
    if not interactive:
        return
    if input("[devkit] copy the old data across now? [y/N] ").strip().lower() not in ("y", "yes"):
        return
    try:
        rows = dbtools.copy(dbtools.builtin_url(), db.url)
    except (dbtools.DbToolError, OSError) as e:
        _say(f"  copy failed: {e}")
        return
    _say(f"  copied: {rows}")
