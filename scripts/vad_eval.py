"""Silero VAD tuning on our real notes: WER and speed with VAD off / default / tuned.

    uv run python scripts/vad_eval.py                    # small + large-v3-turbo, en + vocab prompt
    uv run python scripts/vad_eval.py --models small

Same path as the app (FFmpeg -> 16 kHz WAV -> faster-whisper). Every setting decodes the same
15 notes; the table shows WER, insertions (where hallucinated "I I I" runs show up) and time.
Results also go to `.data/vad_<date>.json`.
"""

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

FOLDER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(FOLDER))

from backend.audio.normalize import normalize  # noqa: E402
from backend.audio.transcribe import NO_CARRY, VAD_TUNED, load, transcribe  # noqa: E402
from backend.audio.vocab import build_prompt, whisper_token_counter  # noqa: E402
from backend.core.config import Settings  # noqa: E402
from backend.eval.wer import ZERO, score  # noqa: E402
from scripts.wer_eval import find_notes, read_references  # noqa: E402

SETTINGS = {
    "vad off": {},
    "vad default": {"vad": {}},
    "vad tuned 0.5": {"vad": VAD_TUNED | {"threshold": 0.5}},
    "0.5 + no carry-over": {"vad": VAD_TUNED | {"threshold": 0.5}, **NO_CARRY},
    "vad sensitive 0.35": {"vad": VAD_TUNED},
    "0.35 + no carry-over (app)": {"vad": VAD_TUNED, **NO_CARRY},
}


def main(argv: list[str] | None = None) -> int:
    """Decode every note with every setting, print and save."""
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--audio-dir", type=Path, default=FOLDER.parents[1] / ".data" / "voice")
    ap.add_argument("--models", nargs="+", default=["small", "large-v3-turbo"])
    args = ap.parse_args(argv)
    settings = Settings(_env_file=None)
    refs = read_references(FOLDER / "voice_references.tsv")
    notes = find_notes(args.audio_dir, list(refs))
    wavs = {i: normalize(p, FOLDER / ".data" / "wer_wav").path for i, p in notes.items()}
    prompt = build_prompt(whisper_token_counter(settings.models_dir))
    rows = []
    for name in args.models:
        m = load(name, models_dir=settings.models_dir)
        for label, opts in SETTINGS.items():
            total, t0, texts = ZERO, time.perf_counter(), {}
            for i, wav in wavs.items():
                rec = transcribe(m, wav, language="en", initial_prompt=prompt, **opts)
                total += score(refs[i], rec.text)
                texts[i] = rec.text
            rows.append(
                {
                    "model": name,
                    "setting": label,
                    "wer": round(total.wer, 4),
                    "ins": total.insertions,
                    "del": total.deletions,
                    "seconds": round(time.perf_counter() - t0, 2),
                    "texts": texts,
                }
            )
    print(f"{len(wavs)} notes, language en + vocab prompt")
    print(f"{'model':<16}{'setting':<24}{'WER':>7}{'ins':>5}{'del':>5}{'time s':>8}")
    for r in rows:
        print(
            f"{r['model']:<16}{r['setting']:<24}{r['wer']:>7.3f}{r['ins']:>5}{r['del']:>5}"
            f"{r['seconds']:>8.2f}"
        )
    out = FOLDER / ".data" / f"vad_{datetime.now():%Y%m%d_%H%M%S}.json"
    out.write_bytes(json.dumps(rows, indent=2, ensure_ascii=False).encode("utf-8"))
    print(f"saved {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
