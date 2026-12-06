"""Voice note -> API -> PostgreSQL -> worker -> LangGraph -> transcript + lead in PostgreSQL.

Two levels, both through the real app, the real database and the real graph + PostgresSaver:
  * fake models (always, when PostgreSQL is here): the glue in backend/pipeline.py, the review
    resume and the draft, with exact expectations;
  * real models (only with DF_GEMINI_API_KEY and our recorded notes in <repo>/.data/voice):
    note 01 through Gemini, checked against its hand label.
"""

import os
from pathlib import Path

import httpx
import pytest
from sqlalchemy.engine import make_url

from backend import pipeline
from backend.ai.gemini import CallMeta
from backend.core.config import ModelMode, Settings
from backend.db import schema
from backend.extract.lead import ExtractedPropertyLead, Extraction
from backend.main import create_app
from backend.workflow.state import TranscriptRecord

pytestmark = pytest.mark.anyio
NOTES = Path(__file__).resolve().parents[3] / ".data" / "voice"


@pytest.fixture(scope="module")
def anyio_backend():
    return "asyncio"


@pytest.fixture(scope="module")
def url():
    test_url = make_url(Settings().database_url).set(database=f"dealersflow_test_{os.getpid()}_e2e")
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
def tone(tmp_path_factory) -> bytes:
    from backend.audio.synth import make_tone

    return make_tone(tmp_path_factory.mktemp("e2e") / "note.ogg", seconds=1.5).read_bytes()


def fake_models(monkeypatch, text: str, lead: dict):
    def transcribe_note(settings, *, src, wav, duration_s, providers=None):
        rec = TranscriptRecord(
            text=text,
            duration_s=duration_s,
            model="fake",
            device="cloud",
            compute_type="api",
            decode_s=0.3,
            provider="gemini",
        )
        return rec, ["gemini: HTTP 503", "whisper: ok in 300 ms"]

    def extract(settings, transcript, *, providers=None):
        found = ExtractedPropertyLead.model_validate(lead)
        return Extraction(
            found,
            {"society": 0.9, "price_pkr": 0.95, "area_marla": 0.95},
            {"price_pkr": "'teen crore' = 30,000,000"},
            CallMeta("gemini", "fake", 5),
            ["gemini: ok in 5 ms"],
        )

    monkeypatch.setattr(pipeline, "transcribe_note", transcribe_note)
    monkeypatch.setattr(pipeline, "extract", extract)


LEAD = {
    "roman_text": "DHA phase 6 mein ek kanal plot chahiye, budget teen crore",
    "message_type": "lead",
    "intent": "buy",
    "property_type": "plot",
    "city": "Lahore",
    "society": "DHA",
    "phase": "Phase 6",
    "area_marla": 20,
    "price_pkr": 30_000_000,
    "summary": "Buyer wants 1 kanal in DHA 6",
    "features": ["corner"],
    "evidence": [{"field": "price_pkr", "quote": "teen crore"}],
}


async def test_a_note_goes_all_the_way_to_a_confirmed_lead_and_a_draft(
    url, tmp_path, tone, monkeypatch
):
    fake_models(monkeypatch, LEAD["roman_text"], LEAD)
    app = create_app(
        Settings(_env_file=None, database_url=url, data_dir=tmp_path), start_worker=False
    )
    async with app.router.lifespan_context(app):
        assert app.state.checkpoints == "postgres"
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://t") as client:
            up = (await client.post("/api/notes", files={"file": ("n.ogg", tone)})).json()
            assert app.state.worker.run_once() is True
            note = (await client.get(up["url"])).json()
            assert note["status"] == "needs_review"  # phone is missing: the dealer adds it
            assert [e["node"] for e in note["events"]] == [
                "transcribe",
                "extract",
                "validate",
                "save",
            ]
            assert note["events"][0]["status"] == "fallback"  # Gemini 503 -> Whisper
            assert note["transcript"]["roman_text"] == LEAD["roman_text"]
            lead = note["lead"]
            assert (lead["price_pkr"], lead["area_marla"], lead["status"]) == (
                30_000_000,
                20,
                "needs_review",
            )
            run = (await client.get(f"/api/workflow/runs/{note['thread_id']}")).json()
            assert run["pending"]["kind"] == "review_fields"
            fixed = {
                k: lead[k]
                for k in (
                    "intent",
                    "property_type",
                    "city",
                    "society",
                    "phase",
                    "price_pkr",
                    "area_marla",
                )
            } | {"phone": "03001234567"}
            r = await client.post(
                f"/api/workflow/runs/{note['thread_id']}/resume", json={"lead": fixed}
            )
            assert r.status_code == 200 and r.json()["pending"]["kind"] == "approve_draft"
            after = (await client.get(up["url"])).json()
            assert after["status"] == "saved" and after["lead"]["status"] == "confirmed"
            assert after["lead"]["phone"] == "03001234567"
            assert (await client.get("/api/leads?status=confirmed")).json()[0]["id"] == lead["id"]
            pipe = (await client.get("/api/system/pipeline")).json()
            assert pipe["checkpoints"] == "postgres" and pipe["worker"]["processed"] == 1


async def test_a_price_question_is_filed_not_drafted(url, tmp_path, tone, monkeypatch):
    query = LEAD | {
        "message_type": "price_query",
        "intent": None,
        "price_pkr": None,
        "area_marla": None,
        "evidence": [],
    }
    fake_models(monkeypatch, "Gulberg 3 mein commercial plot ka rate kya hai", query)
    app = create_app(
        Settings(_env_file=None, database_url=url, data_dir=tmp_path / "b"), start_worker=False
    )
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://t") as client:
            # a different file than the first test, or the sha256 dedupe would return that note
            up = (await client.post("/api/notes", files={"file": ("q.ogg", tone + b"\0")})).json()
            app.state.worker.run_once()
            note = (await client.get(up["url"])).json()
    assert note["status"] == "saved" and note["lead"]["status"] == "filed"


live = pytest.mark.skipif(
    not (Settings().has_gemini_key and (NOTES / "01.ogg").is_file()),
    reason="needs DF_GEMINI_API_KEY and the recorded notes in <repo>/.data/voice",
)


@live
async def test_live_note_01_through_gemini_into_postgres(url, tmp_path):
    settings = Settings(database_url=url, data_dir=tmp_path).model_copy(
        update={"model_mode": ModelMode.CLOUD}
    )
    app = create_app(settings, start_worker=False)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://t", timeout=60
        ) as client:
            data = (NOTES / "01.ogg").read_bytes()
            up = (await client.post("/api/notes", files={"file": ("01.ogg", data)})).json()
            app.state.worker.run_once()
            note = (await client.get(up["url"])).json()
    assert note["status"] == "needs_review", note.get("error")
    lead = note["lead"]
    assert note["transcript"]["provider"] == "gemini"
    assert (lead["intent"], lead["property_type"]) == ("buy", "plot")
    assert "dha" in lead["society"].lower() and lead["area_marla"] == 20
    assert lead["price_pkr"] == 30_000_000
