"""Week 1 glue: audio upload and the dealer workflow through the real FastAPI app."""

import wave

import pytest
from fastapi.testclient import TestClient

from backend.audio.normalize import ffmpeg_available
from backend.audio.synth import make_tone
from backend.core.config import Settings
from backend.main import create_app


@pytest.fixture
def client(tmp_path):
    # no reachable database: checkpoints go to a SQLite file in tmp_path, so the fixed thread
    # ids below never meet an earlier run's checkpoint in the dev database (verify 4 regression)
    settings = Settings(
        _env_file=None,
        data_dir=tmp_path / "data",
        max_upload_mb=1,
        database_url="postgresql+asyncpg://postgres:x@127.0.0.1:9/nope",
    )
    with TestClient(create_app(settings)) as c:
        yield c


needs_ffmpeg = pytest.mark.skipif(not ffmpeg_available(), reason="ffmpeg not on PATH")


@needs_ffmpeg
def test_upload_ogg_and_download_16k_wav(client, tmp_path):
    note = make_tone(tmp_path / "whatsapp.ogg", seconds=1.5)
    r = client.post(
        "/api/audio/normalize", files={"file": ("whatsapp.ogg", note.read_bytes(), "audio/ogg")}
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["source"]["codec"] == "opus"
    assert body["duration_s"] == pytest.approx(1.5, abs=0.08)

    wav = client.get(body["wav_url"])
    assert wav.status_code == 200 and wav.headers["content-type"] == "audio/wav"
    out = tmp_path / "back.wav"
    out.write_bytes(wav.content)
    with wave.open(str(out)) as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (16_000, 1, 2)


def test_upload_rejects_wrong_type_and_garbage(client):
    r = client.post("/api/audio/normalize", files={"file": ("x.exe", b"MZ", "application/x")})
    assert r.status_code == 415
    if ffmpeg_available():
        garbage = {"file": ("x.ogg", b"not audio", "audio/ogg")}
        r = client.post("/api/audio/normalize", files=garbage)
        assert r.status_code == 422


def test_upload_size_limit(client):
    big = b"\0" * (1024 * 1024 + 10)
    r = client.post("/api/audio/normalize", files={"file": ("big.ogg", big, "audio/ogg")})
    assert r.status_code == 413


def test_download_blocks_path_tricks(client):
    assert client.get("/api/audio/..%2F..%2Fsecrets.wav").status_code == 404
    assert client.get("/api/audio/upload-zzzzzzzzzzzz.wav").status_code == 404


def test_workflow_over_http_review_then_approve(client):
    r = client.post(
        "/api/workflow/runs",
        json={"thread_id": "http-1", "source": "text", "raw_text": "plot chahiye"},
    )
    assert r.status_code == 201
    assert r.json()["stage"] == "needs_review"

    lead = {
        "intent": "buy",
        "property_type": "plot",
        "city": "Lahore",
        "society": "Lake City",
        "price_pkr": 18_000_000,
        "area_marla": 10,
        "phone": "03331234567",
    }
    r = client.post("/api/workflow/runs/http-1/resume", json={"lead": lead})
    assert r.json()["stage"] == "awaiting_approval"
    assert "Lake City" in r.json()["pending"]["payload"]["draft"]

    r = client.post("/api/workflow/runs/http-1/resume", json={"approved": True})
    assert r.json()["stage"] == "approved"
    assert client.get("/api/workflow/runs/http-1").json()["history"][-1] == "release"


def test_workflow_http_errors(client):
    assert client.get("/api/workflow/runs/missing").status_code == 404
    client.post("/api/workflow/runs", json={"thread_id": "dup"})
    assert client.post("/api/workflow/runs", json={"thread_id": "dup"}).status_code == 409
    assert client.post("/api/workflow/runs/dup/resume", json={"approved": True}).status_code == 422
    assert client.post("/api/workflow/runs", json={"thread_id": "bad id!"}).status_code == 422
