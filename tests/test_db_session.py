"""The async pool (session.py): URL handling everywhere, then the real thing on PostgreSQL.

Live tests use a throwaway database (dealersflow_test_<pid>_pool) with the schema applied, run
each test inside a transaction that is rolled back (`db` fixture), and skip with the reason on a
PC where no PostgreSQL is reachable.
"""

import asyncio
import os
import time

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.config import Settings
from backend.db import schema, session
from backend.main import create_app

pytestmark = pytest.mark.anyio


@pytest.fixture(scope="module")
def anyio_backend():
    return "asyncio"


# ---- static: every PC -----------------------------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        "postgresql://u:p@h:5432/db",
        "postgresql+psycopg://u:p@h:5432/db",
        "postgresql+asyncpg://u:p@h:5432/db",
    ],
)
def test_app_url_always_uses_asyncpg(url):
    assert session.app_url(url) == "postgresql+asyncpg://u:p@h:5432/db"


def test_app_url_refuses_other_databases():
    with pytest.raises(ValueError, match="must start with postgresql"):
        session.app_url("sqlite:///x.db")


async def test_ping_reports_an_unreachable_server_instead_of_raising():
    engine = session.make_engine("postgresql://postgres:postgres@127.0.0.1:1/nothing")
    try:
        result = await session.ping(engine)
    finally:
        await engine.dispose()
    assert result["ok"] is False and result["error"]
    assert result["checked_out"] == 0  # the failed attempt gave its slot back


# ---- live: PostgreSQL 17 + pgvector ---------------------------------------------------


@pytest.fixture(scope="module")
def url():
    """URL of a throwaway database with the schema applied (the app's URL form)."""
    test_url = make_url(Settings().database_url).set(
        database=f"dealersflow_test_{os.getpid()}_pool"
    )
    rendered = test_url.render_as_string(hide_password=False)
    admin = schema.sync_dsn(rendered)
    try:
        schema.ensure_database(admin)
        schema.apply(admin)
    except schema.DatabaseError as e:
        pytest.skip(f"no usable PostgreSQL here: {e}")
    yield rendered
    schema.drop_database(admin)


@pytest.fixture(scope="module")
async def engine(url):
    eng = session.make_engine(url)
    yield eng
    await eng.dispose()


@pytest.fixture
async def db(engine):
    """A session whose work is rolled back after the test, even if the code under test
    commits (its commits become savepoints inside our outer transaction)."""
    async with engine.connect() as conn:
        outer = await conn.begin()
        s = AsyncSession(
            bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False
        )
        try:
            yield s
        finally:
            await s.close()
            await outer.rollback()


INSERT = text(
    "INSERT INTO inventory (purpose, property_type, city, society, area_marla, price_pkr, notes) "
    "VALUES ('sale', 'plot', 'Lahore', 'DHA Phase 6', 20, 30000000, :t) RETURNING id"
)


async def test_ping_through_a_real_pool(engine):
    result = await session.ping(engine)
    assert result["ok"] is True, result
    assert 0 < result["ping_ms"] < 1000
    assert result["checked_out"] == 0  # returned to the pool after the ping


async def test_session_commit_is_rolled_back_by_the_fixture(db):
    await db.execute(INSERT, {"t": "rollback me"})
    await db.commit()  # a savepoint here, not a real commit
    n = (await db.execute(text("SELECT count(*) FROM inventory"))).scalar_one()
    assert n == 1


async def test_previous_test_left_nothing_behind(db):
    n = (await db.execute(text("SELECT count(*) FROM inventory"))).scalar_one()
    assert n == 0


async def test_pool_never_goes_past_its_limit_under_load(engine):
    peak = 0

    async def one():
        nonlocal peak
        async with engine.connect() as conn:
            peak = max(peak, engine.pool.checkedout())
            await conn.execute(text("SELECT pg_sleep(0.02)"))

    await asyncio.gather(*(one() for _ in range(60)))
    assert peak <= session.POOL_SIZE + session.MAX_OVERFLOW
    assert engine.pool.checkedout() == 0


async def test_50_concurrent_requests_through_the_api(url, tmp_path):
    settings = Settings(_env_file=None, database_url=url, data_dir=tmp_path)
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            t0 = time.perf_counter()
            responses = await asyncio.gather(
                *(client.get("/api/system/database/ping") for _ in range(50))
            )
            elapsed = time.perf_counter() - t0
        bodies = [r.json() for r in responses]
        assert all(r.status_code == 200 for r in responses)
        assert all(b["ok"] for b in bodies), bodies[0]
        assert max(b["checked_out"] for b in bodies) <= session.POOL_SIZE + session.MAX_OVERFLOW
        print(f"\n50 concurrent pings: {elapsed * 1000:.0f} ms total")
        db = app.state.db
    assert db.pool.checkedout() == 0  # lifespan disposed the pool


async def test_system_database_reports_schema_and_pool(url, tmp_path):
    settings = Settings(_env_file=None, database_url=url, data_dir=tmp_path)
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            body = (await client.get("/api/system/database")).json()
    assert body["reachable"] and body["schema_current"]
    assert body["pool"]["ok"] and body["pool"]["max"] == 10
