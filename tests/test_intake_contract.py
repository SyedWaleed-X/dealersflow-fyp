"""The dashboard recorder and the voice endpoint agree (PLAN W8 "Rm: mic -> voice endpoint", done
in week 3): the component posts a multipart `file` to /api/audio/normalize, and that endpoint turns
each format a browser records (WebM/Ogg Opus, Safari's MP4 sent as .m4a) into 16 kHz mono WAV.
The browser half (a fake microphone in headless Edge) is in scripts/smoke.py."""

import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.audio.synth import make_tone
from backend.core.config import Settings
from backend.main import create_app

RECORDER = Path(__file__).resolve().parents[1] / "frontend" / "components" / "VoiceRecorder.tsx"


def test_recorder_posts_a_file_field_to_the_normalize_endpoint():
    src = RECORDER.read_text(encoding="utf-8")
    assert "/api/audio/normalize" in src
    assert 'form.append("file"' in src
    for ext in ('"webm"', '"ogg"', '"m4a"'):  # every format the component can produce
        assert ext in src


@pytest.mark.parametrize("ext", [".webm", ".ogg", ".m4a"])
def test_every_browser_format_comes_back_as_16k_mono_wav(ext, tmp_path):
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg not on PATH")
    note = make_tone(tmp_path / f"browser-note{ext}", seconds=1.5)
    settings = Settings(
        _env_file=None,
        data_dir=tmp_path / "data",
        database_url="postgresql+asyncpg://postgres:x@127.0.0.1:9/nope",
    )
    with TestClient(create_app(settings)) as client:
        r = client.post("/api/audio/normalize", files={"file": (note.name, note.read_bytes())})
    assert r.status_code == 200, r.text
    body = r.json()
    assert (body["sample_rate"], body["channels"]) == (16_000, 1)
    assert 1.2 < body["duration_s"] < 1.8
