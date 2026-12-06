"""Turn any voice note into the one format Whisper and Silero VAD expect:
16 kHz, mono, 16-bit little-endian PCM WAV.

WhatsApp sends .ogg/.opus, iPhones send .m4a, browsers record .webm, people forward .mp3.
Everything goes through normalize() first, so nothing downstream has to care.

    info = normalize("note.ogg", out_dir)      # -> NormalizedAudio(path=..., duration_s=...)
    info = normalize_bytes(upload_bytes, "voice.webm", out_dir)
"""

import json
import shutil
import subprocess
import tempfile
import uuid
import wave
from dataclasses import dataclass
from pathlib import Path

SAMPLE_RATE = 16_000
CHANNELS = 1
SAMPLE_WIDTH = 2  # bytes, i.e. s16le
SUPPORTED = frozenset({".ogg", ".opus", ".mp3", ".m4a", ".aac", ".webm", ".wav"})
MAX_SECONDS = 600.0  # a 10 minute voice note is already unusual; longer is probably a mistake
FFMPEG_TIMEOUT_S = 120


class AudioError(ValueError):
    """The file can't be turned into usable speech audio. Message is safe to show the user."""


class UnsupportedFormat(AudioError):
    """The file type is not a voice note we accept (HTTP 415)."""

    pass


@dataclass(frozen=True)
class SourceInfo:
    """What the original file was: codec, sample rate, channels."""

    codec: str
    sample_rate: int
    channels: int
    duration_s: float


@dataclass(frozen=True)
class NormalizedAudio:
    """The 16 kHz mono WAV made from a note, with its length and source."""

    path: Path
    duration_s: float
    source: SourceInfo


def _run(cmd: list[str]) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(
            cmd, capture_output=True, text=True, timeout=FFMPEG_TIMEOUT_S, check=False
        )
    except FileNotFoundError as e:
        raise AudioError(f"{cmd[0]} not found on PATH - install FFmpeg") from e
    except subprocess.TimeoutExpired as e:
        raise AudioError(f"{cmd[0]} took longer than {FFMPEG_TIMEOUT_S}s, file looks broken") from e


def probe(path: Path) -> SourceInfo:
    """Read the first audio stream's format with ffprobe. Raises AudioError if there is none."""
    result = _run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "a:0",
            "-show_entries",
            "stream=codec_name,sample_rate,channels:format=duration",
            "-of",
            "json",
            str(path),
        ]
    )
    if result.returncode != 0:
        raise AudioError(f"not a readable audio file ({result.stderr.strip()[:200]})")
    data = json.loads(result.stdout or "{}")
    streams = data.get("streams") or []
    if not streams:
        raise AudioError("file has no audio stream")
    s = streams[0]
    duration = float(data.get("format", {}).get("duration") or 0.0)
    return SourceInfo(
        codec=s.get("codec_name", "?"),
        sample_rate=int(s.get("sample_rate", 0)),
        channels=int(s.get("channels", 0)),
        duration_s=duration,
    )


def normalize(
    src: str | Path, out_dir: str | Path | None = None, *, max_seconds: float = MAX_SECONDS
) -> NormalizedAudio:
    """Convert one voice note to 16 kHz mono 16-bit WAV with FFmpeg and verify it."""
    src = Path(src)
    if src.suffix.lower() not in SUPPORTED:
        raise UnsupportedFormat(
            f"'{src.suffix or src.name}' is not a supported voice note format "
            f"({', '.join(sorted(SUPPORTED))})"
        )
    if not src.is_file():
        raise AudioError(f"file not found: {src}")
    if src.stat().st_size == 0:
        raise AudioError("file is empty (0 bytes)")

    source = probe(src)
    if source.duration_s > max_seconds:
        raise AudioError(f"voice note is {source.duration_s:.0f}s, limit is {max_seconds:.0f}s")

    out_dir = Path(out_dir) if out_dir else Path(tempfile.gettempdir()) / "dealersflow-audio"
    out_dir.mkdir(parents=True, exist_ok=True)
    dst = out_dir / f"{src.stem}.16k.wav"
    result = _run(
        [
            "ffmpeg",
            "-nostdin",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(src),
            "-map",
            "0:a:0",
            "-vn",
            "-ac",
            str(CHANNELS),
            "-ar",
            str(SAMPLE_RATE),
            "-c:a",
            "pcm_s16le",
            "-f",
            "wav",
            str(dst),
        ]
    )
    if result.returncode != 0:
        dst.unlink(missing_ok=True)
        raise AudioError(f"ffmpeg could not decode the file ({result.stderr.strip()[:200]})")
    return NormalizedAudio(path=dst, duration_s=_check_wav(dst), source=source)


def normalize_bytes(
    data: bytes,
    filename: str,
    out_dir: str | Path | None = None,
    *,
    max_seconds: float = MAX_SECONDS,
) -> NormalizedAudio:
    """Same as normalize() for an upload held in memory. The temp input is always removed.

    The output is named upload-<12 hex>.16k.wav, so parallel uploads into one out_dir
    never overwrite each other; the stem doubles as an id the API can hand out.
    """
    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED:
        raise UnsupportedFormat(f"'{suffix or filename}' is not a supported voice note format")
    with tempfile.TemporaryDirectory(prefix="df-upload-") as tmp:
        src = Path(tmp) / f"upload-{uuid.uuid4().hex[:12]}{suffix}"
        src.write_bytes(data)
        return normalize(src, out_dir, max_seconds=max_seconds)


def _check_wav(path: Path) -> float:
    """Trust but verify: read the header back. Returns duration in seconds."""
    with wave.open(str(path), "rb") as w:
        if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (
            SAMPLE_RATE,
            CHANNELS,
            SAMPLE_WIDTH,
        ):
            raise AudioError(f"ffmpeg produced the wrong format: {w.getparams()}")
        if w.getnframes() == 0:
            raise AudioError("decoded audio is empty")
        return w.getnframes() / SAMPLE_RATE


def ffmpeg_available() -> bool:
    """True if ffmpeg and ffprobe are on PATH."""
    return shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None
