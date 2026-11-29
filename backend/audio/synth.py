"""Make real encoded test audio with FFmpeg, so tests never depend on files in git.

make_tone(path, seconds=2.0)              # 440 Hz, encoder picked from the extension
make_speech(path, "DHA phase 6 ...")      # Windows only: SAPI voice, then encoded
"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

# roughly what each source really sends: WhatsApp = opus in ogg, iPhone = AAC in m4a, ...
ENCODERS = {
    ".ogg": ["-c:a", "libopus", "-b:a", "24k"],
    ".opus": ["-c:a", "libopus", "-b:a", "24k"],
    ".webm": ["-c:a", "libopus", "-b:a", "32k"],
    ".mp3": ["-c:a", "libmp3lame", "-b:a", "64k"],
    ".m4a": ["-c:a", "aac", "-b:a", "64k"],
    ".aac": ["-c:a", "aac", "-b:a", "64k"],
    ".wav": ["-c:a", "pcm_s16le"],
}


def _ffmpeg(args: list[str]) -> None:
    subprocess.run(
        ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", *args],
        check=True,
        capture_output=True,
        timeout=60,
    )


def make_tone(
    path: Path,
    seconds: float = 2.0,
    *,
    freq: int = 440,
    rate: int = 48_000,
    stereo: bool = True,
    right_silent: bool = False,
) -> Path:
    """A sine tone. With right_silent the tone is only in the left channel (downmix test)."""
    tone = f"sine=frequency={freq}:sample_rate={rate}:duration={seconds}"
    if stereo and right_silent:
        graph = [
            "-f",
            "lavfi",
            "-i",
            tone,
            "-f",
            "lavfi",
            "-i",
            f"anullsrc=r={rate}:cl=mono:d={seconds}",
            "-filter_complex",
            "[0:a][1:a]amerge=inputs=2[a]",
            "-map",
            "[a]",
        ]
    else:
        graph = ["-f", "lavfi", "-i", tone, "-ac", "2" if stereo else "1"]
    _ffmpeg([*graph, *ENCODERS[path.suffix.lower()], str(path)])
    return path


def make_speech(path: Path, text: str) -> Path | None:
    """Spoken sample via the Windows SAPI voice. Returns None where that isn't available."""
    if sys.platform != "win32":
        return None
    with tempfile.TemporaryDirectory() as tmp:
        raw = Path(tmp) / "tts.wav"
        script = (
            "Add-Type -AssemblyName System.Speech;"
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer;"
            f"$s.SetOutputToWaveFile('{raw}');"
            "$s.Speak($env:DF_TTS_TEXT); $s.Dispose()"
        )
        env = {**os.environ, "DF_TTS_TEXT": text}  # text via env: no quoting bugs
        done = subprocess.run(
            ["powershell", "-NoProfile", "-Command", script],
            capture_output=True,
            env=env,
            timeout=60,
            check=False,
        )
        if done.returncode != 0 or not raw.exists():
            return None
        _ffmpeg(["-i", str(raw), *ENCODERS[path.suffix.lower()], str(path)])
    return path
