"""Faster-Whisper speed check: CPU int8 vs GPU float16 on the same voice notes.

    uv run python scripts/asr_bench.py                     DF_WHISPER_MODEL (large-v3-turbo)
    uv run python scripts/asr_bench.py --model small
    uv run python scripts/asr_bench.py some/folder         your own notes too

Notes are spoken by the Windows voice (Roman-Urdu dealer sentences; an English voice, so the
accent is wrong on purpose) plus any audio in the folder you pass. Results are printed and saved
to .data/asr_bench.json in this week folder. Speed only: TTS audio says nothing about accuracy.
"""

import json
import sys
import tempfile
from pathlib import Path

import ctranslate2

FOLDER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(FOLDER))  # run as a plain script: make this folder's backend importable

from backend.audio.normalize import SUPPORTED, normalize  # noqa: E402
from backend.audio.synth import make_speech  # noqa: E402
from backend.audio.transcribe import add_cuda_dll_dirs, load, transcribe  # noqa: E402
from backend.core.config import get_settings  # noqa: E402

DATA = FOLDER / ".data"
SENTENCES = [
    "DHA phase six mein ek kanal plot chahiye, budget saadhe paanch crore.",
    "Bahria Town mein das marla ghar available hai, demand teen crore bees lakh.",
    "Johar Town mein paanch marla flat kiraye pe chahiye, pachaas hazaar mahina.",
]


def main(argv: list[str]) -> int:
    model = argv[argv.index("--model") + 1] if "--model" in argv else get_settings().whisper_model
    folder = next((Path(a) for a in argv if not a.startswith("--") and a != model), None)
    out = DATA / "normalized"
    with tempfile.TemporaryDirectory() as tmp:
        notes = [make_speech(Path(tmp) / f"note{i}.ogg", t) for i, t in enumerate(SENTENCES)]
        notes = [n for n in notes if n]
        if folder:
            notes += sorted(p for p in folder.iterdir() if p.suffix.lower() in SUPPORTED)
        if not notes:
            print("no audio: Windows voice unavailable and no folder given")
            return 1
        wavs = [normalize(n, out).path for n in notes]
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
    sys.exit(main(sys.argv[1:]))
