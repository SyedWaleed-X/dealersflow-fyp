"""Week 2: database. Applies schema.sql to the real DB and shows what is in it, then the
week-1 config + GPU check.

uv run python -m demos.waleed           database + config + GPU
uv run python -m demos.waleed db        database only
"""

import json
import shutil
import subprocess
import sys

from backend.core import gpu
from backend.core.config import get_settings
from backend.db import schema


def database() -> bool:
    settings = get_settings()
    dsn = schema.sync_dsn(settings.database_url)
    print("database:", dsn.split("@")[-1])  # host/db only, never the password
    try:
        if schema.ensure_database(dsn):
            print("  created the database")
        schema.apply(dsn)
        info = schema.describe(dsn)
    except schema.DatabaseError as e:
        print(f"  FAILED: {e}")
        return False
    print(
        f"  PostgreSQL {info.server_version}, pgvector {info.pgvector}, "
        f"schema v{info.schema_version}"
    )
    for table, rows in info.rows.items():
        print(f"  {table:<16} {rows:>6} rows   indexes: {', '.join(info.indexes.get(table, []))}")
    with schema.connect(dsn) as conn:
        plan = conn.execute(
            "EXPLAIN SELECT price_pkr FROM market_listings WHERE city = 'Lahore' "
            "AND society = 'DHA' AND property_type = 'house' AND area_marla BETWEEN 9 AND 11"
        ).fetchall()
    print("  comps query plan (empty table, so Postgres may still pick a seq scan):")
    for (line,) in plan:
        print("    " + line)
    return True


def docker() -> None:
    if not shutil.which("docker"):
        print("docker: not installed (native PostgreSQL is the main path)")
        return
    r = subprocess.run(
        ["docker", "info", "--format", "{{.ServerVersion}}"],
        capture_output=True,
        text=True,
        check=False,
    )
    if r.returncode == 0:
        print(f"docker: daemon running ({r.stdout.strip()}) -> `docker compose up -d` here works")
    else:
        print(
            "docker: installed, daemon NOT running -> compose file checked with "
            "`docker compose config` only"
        )


def config_and_gpu() -> None:
    print("\neffective config (secrets hidden):")
    print(json.dumps(get_settings().public_summary(), indent=2))
    print("\nGPU check (matmul vs CPU, fp16 throughput, 20 AMP training steps) ...")
    report = gpu.probe()
    for key, value in report.as_dict().items():
        print(f"  {key:<20} {value}")
    print("\nready for training:", "YES" if report.ready_for_training else "no - see note above")


if __name__ == "__main__":
    ok = database()
    docker()
    if sys.argv[1:] != ["db"]:
        config_and_gpu()
    # no PostgreSQL on this PC is not a demo failure: the message above says how to get one
    sys.exit(0)
