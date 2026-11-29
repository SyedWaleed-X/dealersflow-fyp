"""Voice notes -> 16 kHz mono WAV -> Faster-Whisper text.

    uv run python -m demos.umer                 sample notes in every format, convert them, then
                                                decode one with Whisper tiny on the CPU (quick)
    uv run python -m demos.umer some/folder     convert your own notes (e.g. WhatsApp exports)
    uv run python -m demos.umer asr [folder] [--model small]
                                                CPU int8 vs GPU float16 benchmark, default model
                                                = DF_WHISPER_MODEL (large-v3-turbo), results
                                                saved to .data/asr_bench.json

Output goes to .data/ inside this folder.
"""

import json
import sys
import tempfile
from pathlib import Path

import ctranslate2

from backend.audio.normalize import SUPPORTED, AudioError, ffmpeg_available, normalize
from backend.audio.synth import make_speech, make_tone
from backend.audio.transcribe import TranscribeError, add_cuda_dll_dirs, load, transcribe
from backend.core.config import get_settings

DATA = Path(__file__).resolve().parents[1] / ".data"
OUT = DATA / "normalized"
# Roman-Urdu dealer sentences read by the Windows voice. It is an English voice, so Urdu words
# come out with an English accent: a hard, honest test. Real voice notes start in week 10.
SENTENCES = [
    "DHA phase six mein ek kanal plot chahiye, budget saadhe paanch crore.",
    "Bahria Town mein das marla ghar available hai, demand teen crore bees lakh.",
    "Johar Town mein paanch marla flat kiraye pe chahiye, pachaas hazaar mahina.",
]


def samples(folder: Path) -> list[Path]:
    made = [
        p
        for p in (make_speech(folder / f"speech{ext}", SENTENCES[0]) for ext in (".ogg", ".m4a"))
        if p
    ]
    made += [make_tone(folder / f"tone{ext}") for ext in (".mp3", ".webm", ".opus")]
    return made


def main() -> int:
    if not ffmpeg_available():
        print("ffmpeg / ffprobe not on PATH - install FFmpeg first")
        return 1
    with tempfile.TemporaryDirectory() as tmp:
        if len(sys.argv) > 1:
            files = sorted(p for p in Path(sys.argv[1]).iterdir() if p.suffix.lower() in SUPPORTED)
        else:
            files = samples(Path(tmp))
        print(f"{'file':<16}{'codec':<10}{'in':<16}{'out':<22}{'secs':>6}")
        failed = 0
        for f in files:
            try:
                r = normalize(f, OUT)
            except AudioError as e:
                print(f"{f.name:<16}FAILED: {e}")
                failed += 1
                continue
            src = f"{r.source.sample_rate}Hz/{r.source.channels}ch"
            print(
                f"{f.name:<16}{r.source.codec:<10}{src:<16}{'16000Hz/1ch/s16 wav':<22}"
                f"{r.duration_s:>6.2f}"
            )
    print(f"\nwav files in {OUT}")
    if failed:
        return 1
    if len(sys.argv) > 1:
        return 0  # your own folder: conversion only, `asr <folder>` decodes it
    speech = sorted(OUT.glob("speech*.16k.wav"))
    return quick_decode(speech[0]) if speech else 0


def quick_decode(wav: Path) -> int:
    """The week-2 check every PC can run: Whisper tiny, CPU, one note."""
    try:
        m = load("tiny", device="cpu", models_dir=get_settings().models_dir)
        rec = transcribe(m, wav)
    except TranscribeError as e:
        print(f"\nwhisper tiny: FAILED: {e}")
        return 1
    rtf = rec.decode_s / max(rec.duration_s, 0.01)
    print(
        f"\nwhisper tiny on cpu/int8: {rec.duration_s:.1f}s audio in {rec.decode_s:.2f}s "
        f"(RTF {rtf:.2f}), language={rec.language} ({rec.language_prob})"
    )
    print(f"  text: {rec.text}")
    return 0


def benchmark(argv: list[str]) -> int:
    model = argv[argv.index("--model") + 1] if "--model" in argv else get_settings().whisper_model
    folder = next((Path(a) for a in argv if not a.startswith("--") and a != model), None)
    with tempfile.TemporaryDirectory() as tmp:
        notes = [make_speech(Path(tmp) / f"note{i}.ogg", t) for i, t in enumerate(SENTENCES)]
        notes = [n for n in notes if n]
        if folder:
            notes += sorted(p for p in folder.iterdir() if p.suffix.lower() in SUPPORTED)
        if not notes:
            print("no audio: Windows TTS unavailable and no folder given")
            return 1
        wavs = [normalize(n, OUT).path for n in notes]
    add_cuda_dll_dirs()
    devices = ["cpu"] + (["cuda"] if ctranslate2.get_cuda_device_count() else [])
    results = []
    for device in devices:
        m = load(model, device=device, models_dir=get_settings().models_dir)
        transcribe(m, wavs[0])  # warm-up: the first call pays CUDA / kernel init, not timed
        print(f"\n{model} on {m.device}/{m.compute_type}: loaded in {m.load_s:.1f}s")
        for wav in wavs:
            rec = transcribe(m, wav)
            rtf = rec.decode_s / max(rec.duration_s, 0.01)
            print(
                f"  {wav.name:<18}{rec.duration_s:>5.1f}s audio {rec.decode_s:>6.2f}s "
                f"RTF {rtf:.3f}  [{rec.language}] {rec.text}"
            )
            results.append(rec.model_dump(mode="json") | {"file": wav.name, "load_s": m.load_s})
        del m
    DATA.mkdir(exist_ok=True)
    (DATA / "asr_bench.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    print(f"\nsaved {DATA / 'asr_bench.json'}")
    if "cuda" not in devices:
        print("no CUDA GPU visible to CTranslate2: CPU only on this PC")
    return 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["asr"]:
        sys.exit(benchmark(sys.argv[2:]))
    sys.exit(main())
