"""schema.sql: static rules always, then the real thing on PostgreSQL 17 + pgvector.

The live tests create a throwaway database (dealersflow_test_<pid>), apply the schema twice,
poke every constraint, and drop it again, so they never touch dealersflow_fyp. On a laptop
without PostgreSQL they skip with the reason; the static checks still run everywhere.
"""

import os
import re
from datetime import date

import psycopg
import pytest

from backend.core.config import Settings
from backend.db import schema

SQL = schema.SCHEMA_SQL.read_text(encoding="utf-8")
FORBIDDEN = re.compile(r"agent|phone|mobile|whatsapp|contact|email|owner_name", re.I)


def table_body(name: str) -> str:
    m = re.search(rf"CREATE TABLE IF NOT EXISTS {name} \((.*?)\n\);", SQL, re.S)
    assert m, f"table {name} not found in schema.sql"
    return m.group(1)


def column_names(name: str) -> list[str]:
    cols = []
    for line in table_body(name).splitlines():
        line = line.split("--")[0].strip()
        if line and not line.startswith(("CONSTRAINT", "CHECK", "UNIQUE")) and line[0].isalpha():
            cols.append(line.split()[0])
    return cols


# ---- static: run on every PC -------------------------------------------------------


def test_sync_dsn_drops_the_driver_part():
    url = "postgresql+asyncpg://postgres:pw@localhost:5432/dealersflow_fyp"
    assert schema.sync_dsn(url) == "postgresql://postgres:pw@localhost:5432/dealersflow_fyp"


def test_sync_dsn_rejects_other_databases():
    with pytest.raises(schema.DatabaseError, match="must start with postgresql"):
        schema.sync_dsn("sqlite:///x.db")


def test_market_listings_has_no_agent_name_or_phone_column():
    cols = column_names("market_listings")
    assert "price_pkr" in cols and "society" in cols  # parsed the right table
    assert not [c for c in cols if FORBIDDEN.search(c)]


def test_every_enum_and_table_is_guarded_for_reruns():
    creates = re.findall(r"^\s*CREATE TYPE \w+ AS ENUM", SQL, re.M)
    assert len(creates) == SQL.count("WHEN duplicate_object") == 5
    assert "CREATE TABLE " not in SQL.replace("CREATE TABLE IF NOT EXISTS", "")
    assert "CREATE INDEX " not in SQL.replace("CREATE INDEX IF NOT EXISTS", "")


def test_drop_database_refuses_real_databases():
    with pytest.raises(schema.DatabaseError, match="refusing"):
        schema.drop_database("postgresql://postgres:postgres@localhost:5432/dealersflow_fyp")


def test_probe_reports_unreachable_without_raising():
    # port 9 = discard, nothing listens there
    result = schema.probe("postgresql+asyncpg://postgres:postgres@127.0.0.1:9/nope")
    assert result["reachable"] is False
    assert "PostgreSQL" in result["error"] and "docker compose" in result["error"]


# ---- live: PostgreSQL 17 + pgvector ------------------------------------------------


@pytest.fixture(scope="module")
def dsn():
    base = schema.sync_dsn(Settings().database_url)  # .env's DF_DATABASE_URL if set
    test_dsn = schema.with_database(base, f"dealersflow_test_{os.getpid()}")
    try:
        schema.ensure_database(test_dsn)
    except schema.DatabaseError as e:
        pytest.skip(f"no PostgreSQL here: {e}")
    try:
        schema.apply(test_dsn)
    except schema.DatabaseError as e:
        schema.drop_database(test_dsn)
        pytest.skip(f"PostgreSQL without pgvector: {e}")
    yield test_dsn
    schema.drop_database(test_dsn)


@pytest.fixture
def conn(dsn):
    with schema.connect(dsn) as c:
        c.execute("TRUNCATE inventory, market_listings RESTART IDENTITY")
        yield c


LISTING = {
    "source": "zameen",
    "source_id": "z-1",
    "property_type": "house",
    "city": "Lahore",
    "society": "DHA",
    "phase": "Phase 6",
    "area_marla": 10,
    "price_pkr": 42_000_000,
    "first_seen": date(2026, 10, 1),
    "last_seen": date(2026, 11, 20),
}


def insert_listing(c, **over):
    row = LISTING | over
    cols = ", ".join(row)
    marks = ", ".join(f"%({k})s" for k in row)
    return c.execute(
        f"INSERT INTO market_listings ({cols}) VALUES ({marks}) RETURNING id, area_sqft", row
    ).fetchone()


def test_applying_twice_changes_nothing(dsn):
    before = schema.describe(dsn)
    schema.apply(dsn)
    after = schema.describe(dsn)
    assert before == after
    assert after.schema_version == schema.SCHEMA_VERSION
    assert after.pgvector and after.server_version.startswith("17")


def test_expected_tables_and_indexes_exist(dsn):
    info = schema.describe(dsn)
    assert set(info.rows) == set(schema.TABLES)
    assert {"market_listings_comps_idx", "market_listings_last_seen_idx"} <= set(
        info.indexes["market_listings"]
    )
    assert {"inventory_filter_idx", "inventory_embedding_hnsw"} <= set(info.indexes["inventory"])


def test_area_in_sqft_follows_the_marla_size(conn):
    _, normal = insert_listing(conn, source_id="a")
    _, dha = insert_listing(conn, source_id="b", marla_sqft=272.25)
    assert float(normal) == 2250.0 and float(dha) == 2722.5


@pytest.mark.parametrize(
    ("bad", "error"),
    [
        ({"price_pkr": 0}, psycopg.errors.CheckViolation),
        ({"area_marla": -5}, psycopg.errors.CheckViolation),
        ({"marla_sqft": 250}, psycopg.errors.CheckViolation),
        ({"last_seen": date(2026, 9, 1)}, psycopg.errors.CheckViolation),
        ({"price_adjusted_pkr": 45_000_000}, psycopg.errors.CheckViolation),  # without adjusted_to
        ({"property_type": "castle"}, psycopg.errors.InvalidTextRepresentation),
        ({"description_masked": "call 0300-1234567 for details"}, psycopg.errors.CheckViolation),
        ({"description_masked": "contact +923001234567"}, psycopg.errors.CheckViolation),
    ],
)
def test_constraints_refuse_bad_rows(conn, bad, error):
    with pytest.raises(error):
        insert_listing(conn, source_id="bad", **bad)


def test_masked_description_is_accepted(conn):
    insert_listing(conn, source_id="ok", description_masked="corner house, call [masked]")


def test_same_listing_twice_is_refused(conn):
    insert_listing(conn)
    with pytest.raises(psycopg.errors.UniqueViolation):
        insert_listing(conn)


def test_comps_query_uses_the_btree_index(conn):
    rows = [
        (f"s{i}", ["DHA", "Bahria Town", "Johar Town", "Gulberg"][i % 4], 5 + i % 20)
        for i in range(2000)
    ]
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO market_listings (source, source_id, property_type, city, society, "
            "area_marla, price_pkr, first_seen, last_seen) VALUES ('olx', %s, 'house', 'Lahore', "
            "%s, %s, 30000000, '2026-10-01', '2026-11-01')",
            rows,
        )
    conn.execute("ANALYZE market_listings")
    plan = conn.execute(
        "EXPLAIN SELECT price_pkr FROM market_listings WHERE city = 'Lahore' "
        "AND society = 'DHA' AND property_type = 'house' AND area_marla BETWEEN 9 AND 11"
    ).fetchall()
    text = "\n".join(r[0] for r in plan)
    assert "market_listings_comps_idx" in text, text


def test_pgvector_nearest_neighbour(conn):
    def vec(i: int) -> str:
        v = [0.0] * 768
        v[i] = 1.0
        return "[" + ",".join(map(str, v)) + "]"

    for i, society in enumerate(["DHA", "Bahria Town", "Johar Town"]):
        conn.execute(
            "INSERT INTO inventory (property_type, city, society, area_marla, price_pkr, "
            "embedding) VALUES ('house', 'Lahore', %s, 10, 40000000, %s::vector)",
            (society, vec(i)),
        )
    nearest = conn.execute(
        "SELECT society FROM inventory ORDER BY embedding <=> %s::vector LIMIT 1", (vec(1),)
    ).fetchone()[0]
    assert nearest == "Bahria Town"


def test_wrong_vector_size_is_refused(conn):
    with pytest.raises(psycopg.errors.DataException):
        conn.execute(
            "INSERT INTO inventory (property_type, city, society, area_marla, price_pkr, "
            "embedding) VALUES ('plot', 'Lahore', 'DHA', 4, 1, '[1,2,3]'::vector)"
        )


def test_updated_at_moves_on_update(conn):
    row_id, created = conn.execute(
        "INSERT INTO inventory (property_type, city, society, area_marla, price_pkr) "
        "VALUES ('flat', 'Lahore', 'Gulberg', 3, 9000000) RETURNING id, updated_at"
    ).fetchone()
    updated = conn.execute(
        "UPDATE inventory SET status = 'sold' WHERE id = %s RETURNING updated_at", (row_id,)
    ).fetchone()[0]
    assert updated >= created


def test_clashing_enum_from_another_app_stops_loudly(dsn):
    # regression: dealersflow_fyp had an old prototype's property_type enum (PLOT, HOUSE, ...)
    # and the IF-NOT-EXISTS guard silently built our tables on it
    clash = schema.with_database(dsn, f"dealersflow_test_{os.getpid()}_clash")
    schema.ensure_database(clash)
    try:
        with schema.connect(clash) as c:
            c.execute("CREATE TYPE lead_intent AS ENUM ('BUY', 'SELL')")
        with pytest.raises(schema.DatabaseError, match="lead_intent has labels"):
            schema.apply(clash)
    finally:
        schema.drop_database(clash)
