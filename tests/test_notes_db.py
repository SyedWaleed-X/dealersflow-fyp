"""Voice-note tables (schema v3) and backend/db/notes.py on a real PostgreSQL, plus the routes.

A throwaway database (dealersflow_test_<pid>_notes) gets the schema; every test starts from
empty tables. Skips with the reason on a PC without PostgreSQL.
"""

import hashlib
import os

import httpx
import psycopg
import pytest
from psycopg.rows import dict_row
from sqlalchemy.engine import make_url

from backend.core.config import Settings
from backend.db import notes, schema, session
from backend.main import create_app

pytestmark = pytest.mark.anyio


@pytest.fixture(scope="module")
def anyio_backend():
    return "asyncio"


@pytest.fixture(scope="module")
def url():
    test_url = make_url(Settings().database_url).set(
        database=f"dealersflow_test_{os.getpid()}_notes"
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


@pytest.fixture
def conn(url):
    with psycopg.connect(schema.sync_dsn(url), autocommit=True, row_factory=dict_row) as c:
        c.execute("TRUNCATE voice_note, task RESTART IDENTITY CASCADE")
        yield c


def note_in(seed: str = "a", **over) -> notes.NoteIn:
    base = {
        "sha256": hashlib.sha256(seed.encode()).hexdigest(),
        "source": "mic",
        "filename": "n.ogg",
        "codec": "opus",
        "bytes": 1000,
        "duration_s": 6.2,
        "audio_path": "x.ogg",
        "wav_path": "x.16k.wav",
    }
    return notes.NoteIn.model_validate(base | over)


def test_a_week3_database_gains_the_rent_intents(url):
    # regression guard for the upgrade path: buy/sell only (weeks 2-3) -> + rent, rent_out
    old = schema.with_database(schema.sync_dsn(url), f"dealersflow_test_{os.getpid()}_v2")
    schema.ensure_database(old)
    try:
        with schema.connect(old) as c:
            c.execute("CREATE TYPE lead_intent AS ENUM ('buy', 'sell')")
        schema.apply(old)
        schema.apply(old)  # and again: still idempotent
        with schema.connect(old) as c:
            labels = [
                r[0]
                for r in c.execute(
                    "SELECT e.enumlabel FROM pg_enum e JOIN pg_type t ON t.oid = e.enumtypid "
                    "WHERE t.typname = 'lead_intent' ORDER BY e.enumsortorder"
                )
            ]
        assert labels == ["buy", "sell", "rent", "rent_out"]
    finally:
        schema.drop_database(old)


def test_a_note_and_its_job_are_stored_together(conn):
    note_id, new = notes.create_note(conn, note_in())
    assert new and note_id.startswith("note-")
    task = conn.execute("SELECT kind, payload, thread_id, status FROM task").fetchone()
    assert task["kind"] == "transcribe" and task["payload"] == {"note_id": note_id}
    row = conn.execute("SELECT thread_id, status FROM voice_note").fetchone()
    assert row["thread_id"] == task["thread_id"] and row["status"] == "queued"


def test_the_same_file_twice_is_one_note_and_one_job(conn):
    first, _ = notes.create_note(conn, note_in("same"))
    again, new = notes.create_note(conn, note_in("same"))
    assert (again, new) == (first, False)
    assert conn.execute("SELECT count(*) AS n FROM task").fetchone()["n"] == 1


def test_no_note_without_its_job(conn, monkeypatch):
    def broken(*a, **k):
        raise psycopg.errors.CheckViolation("queue refused")

    monkeypatch.setattr(notes, "enqueue", broken)
    with pytest.raises(psycopg.errors.CheckViolation):
        notes.create_note(conn, note_in("lonely"))
    assert conn.execute("SELECT count(*) AS n FROM voice_note").fetchone()["n"] == 0


def _lead(conn, note_id, **over):
    fields = {
        "message_type": "lead",
        "intent": "rent",
        "property_type": "house",
        "society": "Valencia",
        "price_pkr": 75_000,
        "features": ["portion"],
    } | over
    return notes.save_lead(
        conn,
        note_id,
        fields,
        confidence={"price_pkr": 0.95},
        checks={"price_pkr": "'pachattar hazar' = 75,000"},
        evidence=[{"field": "price_pkr", "quote": "pachattar hazar"}],
        extractor="gemini/gemini-3.5-flash-lite",
        status="needs_review",
    )


def test_transcript_and_lead_upserts_replace_not_duplicate(conn):
    note_id, _ = notes.create_note(conn, note_in())
    rec = {"text": "x", "model": "m", "device": "cloud", "decode_s": 1.234, "provider": "gemini"}
    notes.save_transcript(conn, note_id, rec, roman_text="x")
    notes.save_transcript(conn, note_id, rec | {"text": "y"})
    t = conn.execute("SELECT text, roman_text, decode_ms FROM transcript").fetchone()
    assert t == {"text": "y", "roman_text": "x", "decode_ms": 1234}  # roman text kept
    first = _lead(conn, note_id)
    assert _lead(conn, note_id, price_pkr=80_000) == first
    row = conn.execute("SELECT price_pkr, intent::text AS intent FROM lead").fetchone()
    assert row == {"price_pkr": 80_000, "intent": "rent"}


@pytest.mark.parametrize(
    ("sql", "error"),
    [
        ("UPDATE lead SET status = 'confirmed'", psycopg.errors.CheckViolation),  # no timestamp
        ("UPDATE lead SET phone = 'call me'", psycopg.errors.CheckViolation),
        ("UPDATE lead SET message_type = 'spam'", psycopg.errors.CheckViolation),
        ("UPDATE voice_note SET status = 'lost'", psycopg.errors.CheckViolation),
        (
            "INSERT INTO run_event (note_id, node, status) SELECT id, 'Bad Node', 'ok' FROM "
            "voice_note",
            psycopg.errors.CheckViolation,
        ),
    ],
)
def test_constraints_refuse_bad_rows(conn, sql, error):
    note_id, _ = notes.create_note(conn, note_in())
    _lead(conn, note_id)
    with pytest.raises(error):
        conn.execute(sql)


def test_deleting_a_note_removes_everything_it_owns(conn):
    note_id, _ = notes.create_note(conn, note_in())
    _lead(conn, note_id)
    notes.add_event(conn, note_id, "transcribe", "ok", ms=5)
    conn.execute("DELETE FROM voice_note WHERE id = %s", (note_id,))
    assert (
        conn.execute(
            "SELECT (SELECT count(*) FROM lead) + (SELECT count(*) FROM run_event) AS n"
        ).fetchone()["n"]
        == 0
    )


async def test_detail_reads_transcript_lead_and_timeline_in_order(url, conn):
    note_id, _ = notes.create_note(conn, note_in())
    notes.save_transcript(
        conn, note_id, {"text": "t", "model": "m", "device": "cpu", "decode_s": 0.5}
    )
    _lead(conn, note_id)
    for node in ("transcribe", "extract", "save"):
        notes.add_event(conn, note_id, node, "ok", ms=3, detail={"n": node})
    engine = session.make_engine(url)
    try:
        async with session.make_sessionmaker(engine)() as s:
            d = await notes.get_note(s, note_id)
            assert d is not None and d.transcript.decode_ms == 500
            assert d.lead.price_pkr == 75_000 and d.lead.checks["price_pkr"].startswith("'pach")
            assert [e.node for e in d.events] == ["transcribe", "extract", "save"]
            assert [x.id for x in await notes.list_notes(s)] == [note_id]
            assert len(await notes.list_leads(s, "needs_review")) == 1
            assert await notes.list_leads(s, "confirmed") == []
            assert (await notes.counts(s))["notes_queued"] == 1
            assert await notes.get_note(s, "note-000000000000") is None
    finally:
        await engine.dispose()


async def test_upload_route_stores_queues_and_dedupes(url, conn, tmp_path, sample_ogg):
    settings = Settings(_env_file=None, database_url=url, data_dir=tmp_path)
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        app.state.pg.wait(timeout=10)
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://t") as client:
            files = {"file": ("note.ogg", sample_ogg, "audio/ogg")}
            r = await client.post("/api/notes", files=files, data={"source": "mic"})
            assert r.status_code == 202, r.text
            body = r.json()
            again = await client.post("/api/notes", files=files)
            assert again.json() == body | {"new": False}
            d = (await client.get(body["url"])).json()
            assert d["status"] == "queued" and d["source"] == "mic" and d["duration_s"] > 0
            audio = await client.get(body["url"] + "/audio")
            assert audio.status_code == 200 and audio.content == sample_ogg
            bad = await client.post("/api/notes", files={"file": ("x.txt", b"hi", "text/plain")})
            assert bad.status_code == 415
            assert (await client.get("/api/notes/note-000000000000")).status_code == 404


async def test_read_routes_say_the_database_is_down(tmp_path):
    settings = Settings(
        _env_file=None,
        data_dir=tmp_path,
        database_url="postgresql://postgres:postgres@127.0.0.1:1/nothing",
    )
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://t") as client:
            r = await client.get("/api/notes")
    assert r.status_code == 503 and "PostgreSQL" in r.json()["detail"]


@pytest.fixture(scope="module")
def sample_ogg(tmp_path_factory) -> bytes:
    from backend.audio.synth import make_tone

    path = make_tone(tmp_path_factory.mktemp("ogg") / "tone.ogg", seconds=1.5)
    return path.read_bytes()


def test_a_database_upgraded_by_a_newer_week_still_passes_the_label_check(url):
    # regression (6 Dec 2026, verify 4): every week folder shares the dev database; once week 4
    # added rent/rent_out, week 3's exact-match check refused it. Labels are only ever added,
    # so the check now asks "contains", and a clashing type (BUY/SELL) still stops loudly.
    newer = schema.with_database(schema.sync_dsn(url), f"dealersflow_test_{os.getpid()}_newer")
    schema.ensure_database(newer)
    try:
        with schema.connect(newer) as c:
            c.execute("CREATE TYPE lead_intent AS ENUM ('buy', 'sell', 'rent', 'rent_out', 'swap')")
        schema.apply(newer)  # must not raise
    finally:
        schema.drop_database(newer)


async def test_deleting_a_note_removes_rows_job_and_files(url, conn, tmp_path, sample_ogg):
    settings = Settings(_env_file=None, database_url=url, data_dir=tmp_path)
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        app.state.pg.wait(timeout=10)
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://t") as client:
            up = (
                await client.post("/api/notes", files={"file": ("d.ogg", sample_ogg + b"d")})
            ).json()
            files = list((tmp_path / "notes").iterdir())
            assert len(files) == 2  # the original and its 16 kHz WAV
            r = await client.delete(up["url"])
            assert r.status_code == 204
            assert (await client.get(up["url"])).status_code == 404
            assert (await client.delete(up["url"])).status_code == 404
    assert not any(f.exists() for f in files)
    assert conn.execute("SELECT count(*) AS n FROM task").fetchone()["n"] == 0
