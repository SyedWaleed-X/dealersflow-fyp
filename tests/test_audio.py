import array
import wave

import pytest

from backend.audio import normalize as audio
from backend.audio.synth import make_speech, make_tone

pytestmark = pytest.mark.skipif(not audio.ffmpeg_available(), reason="ffmpeg/ffprobe not on PATH")

VOICE_NOTE_FORMATS = [".ogg", ".opus", ".mp3", ".m4a", ".webm", ".wav"]


def read_samples(path):
    """(wave params, int16 samples) of a mono 16-bit wav."""
    with wave.open(str(path), "rb") as w:
        params = w.getparams()
        samples = array.array("h", w.readframes(w.getnframes()))
    return params, samples


def crossings_per_second(samples: array.array, rate: int) -> float:
    """A clean sine crosses zero twice per cycle, so 440 Hz -> ~880 crossings/s."""
    flips = sum(1 for a, b in zip(samples, samples[1:], strict=False) if (a < 0) != (b < 0))
    return flips / (len(samples) / rate)


@pytest.mark.parametrize("ext", VOICE_NOTE_FORMATS)
def test_every_format_becomes_16k_mono_pcm(tmp_path, ext):
    src = make_tone(tmp_path / f"note{ext}", seconds=2.0, rate=48_000, stereo=True)
    out = audio.normalize(src, tmp_path / "out")

    params, samples = read_samples(out.path)
    assert (params.framerate, params.nchannels, params.sampwidth) == (16_000, 1, 2)
    assert out.duration_s == pytest.approx(2.0, abs=0.08)  # codecs pad a few ms
    assert out.source.channels == 2
    # the tone itself survived resampling + downmix
    assert crossings_per_second(samples, 16_000) == pytest.approx(880, rel=0.03)


def test_downmix_keeps_audio_that_was_only_in_one_channel(tmp_path):
    """FFmpeg's -ac 1 averages L and R, so a left-only tone comes out at half level (-6 dB).

    Lossless wav on purpose: AAC/opus move peaks around, which made an earlier version of this
    test flaky (measured: left-only m4a peak 2641 vs the expected 2047 from wav).
    """
    left = make_tone(tmp_path / "left_only.wav", right_silent=True)
    with wave.open(str(left)) as w:
        src_peak = max(abs(s) for s in array.array("h", w.readframes(w.getnframes())))
    _, samples = read_samples(audio.normalize(left, tmp_path / "out").path)
    assert max(abs(s) for s in samples) == pytest.approx(src_peak / 2, rel=0.02)


def test_normalize_bytes_cleans_up_and_works(tmp_path):
    data = make_tone(tmp_path / "up.webm").read_bytes()
    out = audio.normalize_bytes(data, "voice-note.webm", tmp_path / "out")
    assert out.path.exists() and out.duration_s > 1.5


def test_two_uploads_into_one_folder_do_not_overwrite_each_other(tmp_path):
    data = make_tone(tmp_path / "a.ogg").read_bytes()
    first = audio.normalize_bytes(data, "note.ogg", tmp_path / "out")
    second = audio.normalize_bytes(data, "note.ogg", tmp_path / "out")
    assert first.path != second.path
    assert first.path.exists() and second.path.exists()


def test_unsupported_extension_is_refused_before_ffmpeg_runs(tmp_path):
    bad = tmp_path / "virus.exe"
    bad.write_bytes(b"MZ....")
    with pytest.raises(audio.UnsupportedFormat):
        audio.normalize(bad)


def test_empty_file(tmp_path):
    empty = tmp_path / "empty.ogg"
    empty.touch()
    with pytest.raises(audio.AudioError, match="empty"):
        audio.normalize(empty)


def test_missing_file(tmp_path):
    with pytest.raises(audio.AudioError, match="not found"):
        audio.normalize(tmp_path / "ghost.mp3")


def test_text_file_with_audio_extension(tmp_path):
    fake = tmp_path / "fake.ogg"
    fake.write_text("this is not audio, just a renamed text file")
    with pytest.raises(audio.AudioError):
        audio.normalize(fake)


def test_video_without_audio_track(tmp_path):
    import subprocess

    silent_video = tmp_path / "screen.webm"
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc=duration=1:size=64x64:rate=5",
            "-c:v",
            "libvpx",
            str(silent_video),
        ],
        check=True,
    )
    with pytest.raises(audio.AudioError, match="no audio stream"):
        audio.normalize(silent_video)


def test_too_long_is_refused(tmp_path):
    src = make_tone(tmp_path / "long.mp3", seconds=3.0)
    with pytest.raises(audio.AudioError, match="limit"):
        audio.normalize(src, max_seconds=2.0)


def test_real_speech_sample(tmp_path):
    src = make_speech(tmp_path / "speech.ogg", "DHA phase six mein ek kanal plot available hai")
    if src is None:
        pytest.skip("no Windows SAPI voice here")
    out = audio.normalize(src, tmp_path)
    _, samples = read_samples(out.path)
    assert out.duration_s > 1.0
    assert max(abs(s) for s in samples) > 1000  # actual speech energy, not silence
