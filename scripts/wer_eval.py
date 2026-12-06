"""First baseline WER on real voice notes: no prompt vs initial_prompt vs hotwords.

    uv run python scripts/wer_eval.py          # notes in .data/voice, text in voice_references.tsv
    uv run python scripts/wer_eval.py --models small large-v3-turbo --languages auto en
    uv run python scripts/wer_eval.py --models --gemini gemini-3.5-transcribe gemini-3.8-flash

Notes are files named like the ids in the references TSV (01.ogg, 02.m4a, ...). Each note goes
through the same path as the app (FFmpeg -> 16 kHz WAV -> faster-whisper). Results: a table on
screen and `.data/wer_<date>.json` with every transcript, so any number can be checked by hand.
Only use real human recordings here: a synthetic voice says nothing about accuracy.
"""

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

FOLDER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(FOLDER))

from backend.ai.gemini import ModelError  # noqa: E402
from backend.audio.gemini_asr import transcribe_gemini  # noqa: E402
from backend.audio.normalize import SUPPORTED, normalize  # noqa: E402
from backend.audio.transcribe import load, transcribe  # noqa: E402
from backend.audio.vocab import build_prompt, whisper_token_counter  # noqa: E402
from backend.core.config import Settings  # noqa: E402
from backend.eval.wer import ZERO, score  # noqa: E402

SETTINGS = ("none", "prompt", "hotwords")


def read_references(tsv: Path) -> dict[str, str]:
    """Note id -> reference text from the TSV."""
    rows = tsv.read_text(encoding="utf-8").splitlines()[1:]
    return dict(line.split("\t", 1) for line in rows if line.strip())


def find_notes(audio_dir: Path, ids: list[str]) -> dict[str, Path]:
    """Note id -> audio file, for the ids that have a recording."""
    found = {}
    for f in sorted(audio_dir.glob("*")):
        if f.suffix.lower() in SUPPORTED and f.stem in ids:
            found[f.stem] = f
    return found


def run(
    audio_dir: Path,
    refs_tsv: Path,
    models: list[str],
    languages: list[str],
    device: str,
    out_dir: Path,
    gemini_models: list[str] | None = None,
) -> dict:
    """Decode every note with every model / language / prompt setting and score it."""
    # the repo .env is read only for the Gemini key; models and paths stay at their defaults
    settings = Settings()
    refs = read_references(refs_tsv)
    notes = find_notes(audio_dir, list(refs))
    if not notes:
        raise SystemExit(f"no voice notes named like {list(refs)[:3]}... in {audio_dir}")
    wav_dir = out_dir / "wer_wav"
    normalized = {i: normalize(p, wav_dir) for i, p in notes.items()}
    wavs = {i: n.path for i, n in normalized.items()}
    prompt = build_prompt(whisper_token_counter(settings.models_dir))
    report: dict = {
        "date": datetime.now().isoformat(timespec="seconds"),
        "notes": len(wavs),
        "missing": sorted(set(refs) - set(notes)),
        "prompt": prompt,
        "runs": [],
    }
    for name in models:
        m = load(name, device=device, models_dir=settings.models_dir)
        for lang in languages:
            for setting in SETTINGS:
                total, total_raw, per_note, t0 = ZERO, ZERO, [], time.perf_counter()
                for i, wav in wavs.items():
                    rec = transcribe(
                        m,
                        wav,
                        language=None if lang == "auto" else lang,
                        initial_prompt=prompt if setting == "prompt" else None,
                        hotwords=prompt if setting == "hotwords" else None,
                    )
                    s, raw = score(refs[i], rec.text), score(refs[i], rec.text, normalised=False)
                    total, total_raw = total + s, total_raw + raw
                    per_note.append(
                        {
                            "id": i,
                            "text": rec.text,
                            "language": rec.language,
                            "wer": round(s.wer, 3),
                            "raw_wer": round(raw.wer, 3),
                        }
                    )
                report["runs"].append(
                    {
                        "model": name,
                        "device": m.device,
                        "compute_type": m.compute_type,
                        "language": lang,
                        "setting": setting,
                        "wer": round(total.wer, 4),
                        "raw_wer": round(total_raw.wer, 4),
                        "cer": round(total.cer, 4),
                        "sub_del_ins": [total.substitutions, total.deletions, total.insertions],
                        "decode_s": round(time.perf_counter() - t0, 2),
                        "per_note": per_note,
                    }
                )
    for name in gemini_models or []:
        total, total_raw, per_note, t0 = ZERO, ZERO, [], time.perf_counter()
        for i, src in notes.items():
            try:
                rec = transcribe_gemini(
                    settings, src, duration_s=normalized[i].duration_s, model=name
                )
                text = rec.text
            except ModelError as e:  # one failed note counts as all words deleted, and says why
                text = ""
                print(f"  {name} {i}: {e}")
            s, raw = score(refs[i], text), score(refs[i], text, normalised=False)
            total, total_raw = total + s, total_raw + raw
            per_note.append(
                {
                    "id": i,
                    "text": text,
                    "language": "ur-Latn",
                    "wer": round(s.wer, 3),
                    "raw_wer": round(raw.wer, 3),
                }
            )
        report["runs"].append(
            {
                "model": name,
                "device": "cloud",
                "compute_type": "api",
                "language": "roman",
                "setting": "prompt",
                "wer": round(total.wer, 4),
                "raw_wer": round(total_raw.wer, 4),
                "cer": round(total.cer, 4),
                "sub_del_ins": [total.substitutions, total.deletions, total.insertions],
                "decode_s": round(time.perf_counter() - t0, 2),
                "per_note": per_note,
            }
        )
    return report


def table(report: dict) -> str:
    """The report as a text table."""
    missing = f", missing {report['missing']}" if report["missing"] else ""
    head = f"{'model':<22}{'device':<7}{'lang':<6}{'setting':<10}{'WER':>7}{'raw WER':>9}{'CER':>7}"
    lines = [f"{report['notes']} notes{missing}", head + "  S/D/I"]
    for r in report["runs"]:
        s, d, i = r["sub_del_ins"]
        lines.append(
            f"{r['model']:<22}{r['device']:<7}{r['language']:<6}{r['setting']:<10}"
            f"{r['wer']:>7.3f}{r['raw_wer']:>9.3f}{r['cer']:>7.3f}  {s}/{d}/{i}"
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Parse arguments, run, print and save the report."""
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    # one shared set of real notes for every week (repo-root .data/, gitignored)
    ap.add_argument("--audio-dir", type=Path, default=FOLDER.parents[1] / ".data" / "voice")
    ap.add_argument("--refs", type=Path, default=FOLDER / "voice_references.tsv")
    ap.add_argument("--models", nargs="*", default=["large-v3-turbo"])
    ap.add_argument("--gemini", nargs="*", default=[], help="Gemini models to compare (cloud)")
    ap.add_argument("--languages", nargs="+", default=["auto", "en"])
    ap.add_argument("--device", default="auto")
    ap.add_argument("--out", type=Path, default=FOLDER / ".data")
    args = ap.parse_args(argv)
    report = run(
        args.audio_dir, args.refs, args.models, args.languages, args.device, args.out, args.gemini
    )
    out = args.out / f"wer_{datetime.now():%Y%m%d_%H%M%S}.json"
    out.write_bytes(json.dumps(report, indent=2, ensure_ascii=False).encode("utf-8"))
    print(table(report))
    print(f"saved {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
