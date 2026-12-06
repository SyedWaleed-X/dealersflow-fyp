"""The speech gate before ASR: real Silero VAD on a beep and on a real note."""

import shutil
from pathlib import Path

import pytest

from backend.audio.asr import MIN_SPEECH_S, speech_seconds
from backend.audio.normalize import normalize
from backend.audio.synth import make_tone

NOTES = Path(__file__).resolve().parents[3] / ".data" / "voice"
pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not on PATH")


def test_a_beep_has_no_speech(tmp_path):
    # the smoke test's fake microphone plays a tone; Gemini once made a lead out of it
    wav = normalize(make_tone(tmp_path / "beep.ogg", seconds=2.3), tmp_path).path
    assert speech_seconds(wav) < MIN_SPEECH_S


def test_a_real_note_has_speech(tmp_path):
    note = NOTES / "04.ogg"
    if not note.is_file():
        pytest.skip("the recorded notes are not on this PC (<repo>/.data/voice)")
    assert speech_seconds(normalize(note, tmp_path).path) > 3.0
