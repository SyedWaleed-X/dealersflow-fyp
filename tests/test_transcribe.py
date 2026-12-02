"""Faster-Whisper decoding: device choice (pure), then real decodes on CPU and on the GPU.

The real tests use Whisper `tiny` (75 MB, downloaded once into <repo>/.models) on a spoken
note made by the Windows voice and pushed through normalize.py, the same path a voice note
takes. They skip with the reason when there is no internet for the first download, no
Windows voice, or no CUDA GPU.
"""

import shutil
from pathlib import Path

import pytest

from backend.audio.normalize import normalize
from backend.audio.synth import make_speech, make_tone
from backend.audio.transcribe import (
    COMPUTE_TYPE,
    TranscribeError,
    cuda_devices,
    load,
    pick_device,
    transcribe,
)
from backend.core.config import Settings
from backend.workflow.state import TranscriptRecord

MODELS = Settings(_env_file=None).models_dir


@pytest.mark.parametrize(
    ("requested", "gpus", "expected"),
    [("auto", 1, "cuda"), ("auto", 0, "cpu"), ("cpu", 1, "cpu"), ("cuda", 2, "cuda")],
)
def test_pick_device(requested, gpus, expected):
    assert pick_device(requested, gpus) == expected


def test_cuda_without_gpu_is_a_clear_error():
    with pytest.raises(TranscribeError, match="no usable CUDA GPU"):
        pick_device("cuda", 0)


def test_unknown_device_is_refused():
    with pytest.raises(TranscribeError, match="unknown device"):
        pick_device("tpu", 0)


def test_compute_types_match_the_hardware():
    assert COMPUTE_TYPE == {"cuda": "float16", "cpu": "int8"}


@pytest.fixture(scope="module")
def spoken_wav(tmp_path_factory) -> Path:
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg not on PATH")
    tmp = tmp_path_factory.mktemp("asr")
    note = make_speech(tmp / "note.ogg", "DHA phase six mein ek kanal plot chahiye")
    if note is None:
        pytest.skip("no Windows TTS voice to make a spoken note")
    return normalize(note, tmp).path


@pytest.fixture(scope="module")
def tiny_cpu():
    try:
        return load("tiny", device="cpu", models_dir=MODELS)
    except TranscribeError as e:
        pytest.skip(f"Whisper tiny not available (first run needs internet): {e}")


def test_cpu_decode_returns_the_agreed_record(tiny_cpu, spoken_wav):
    rec = transcribe(tiny_cpu, spoken_wav)
    assert isinstance(rec, TranscriptRecord)
    assert (rec.device, rec.compute_type, rec.model) == ("cpu", "int8", "tiny")
    assert rec.text and rec.segments
    assert 1.0 < rec.duration_s < 10.0
    assert rec.segments[-1].end_s <= rec.duration_s + 0.5
    # it heard the phrase (tiny is weak on Urdu; "DHA" / "phase" / "plot" are English words)
    assert any(w in rec.text.lower() for w in ("dha", "d.h.a", "phase", "plot", "kanal")), rec.text
    TranscriptRecord.model_validate(rec.model_dump(mode="json"))  # survives JSON state


def test_silence_like_tone_gives_little_or_no_text(tiny_cpu, tmp_path):
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg not on PATH")
    wav = normalize(make_tone(tmp_path / "tone.ogg", seconds=2.0), tmp_path).path
    rec = transcribe(tiny_cpu, wav)
    assert len(rec.text) < 40  # a pure tone has no words; Whisper may still guess a short one


def test_forced_language_is_reported(tiny_cpu, spoken_wav):
    rec = transcribe(tiny_cpu, spoken_wav, language="en")
    assert rec.language == "en"


def test_gpu_without_cublas_counts_as_no_gpu(monkeypatch):
    # regression: fresh laptop set up without the GPU packages saw the GPU, then every decode
    # failed with "cublas64_12.dll is not found"; auto mode must fall back to the CPU instead
    import backend.audio.transcribe as t

    monkeypatch.setattr(t.ctranslate2, "get_cuda_device_count", lambda: 1)
    monkeypatch.setattr(t, "cublas_loadable", lambda: False)
    assert t.cuda_devices() == 0
    assert t.pick_device("auto", t.cuda_devices()) == "cpu"


@pytest.mark.skipif(cuda_devices() == 0, reason="no usable CUDA GPU (or cuBLAS 12 missing)")
def test_gpu_decode_float16(spoken_wav):
    try:
        m = load("tiny", device="cuda", models_dir=MODELS)
    except TranscribeError as e:
        if "cublas" in str(e).lower() or "download" in str(e).lower():
            pytest.skip(str(e))
        raise
    rec = transcribe(m, spoken_wav)
    assert (rec.device, rec.compute_type) == ("cuda", "float16")
    assert rec.text
