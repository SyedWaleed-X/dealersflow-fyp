"""Field accuracy of lead extraction on our 15 real notes: Gemini vs local Qwen.

    uv run python scripts/extract_eval.py                                # on the reference text
    uv run python scripts/extract_eval.py --wer-json .data/wer_X.json --run gemini-3.5-transcribe
    uv run python scripts/extract_eval.py --providers ollama --ollama-model qwen3:1.7b

Input text is either the hand-written reference (the extractor's ceiling: perfect speech) or
the transcripts one ASR run produced (what the dealer really gets). Labels:
extraction_references.jsonl (hand-labelled from voice_script.md, "?" = ambiguous, skipped).
Results: a table on screen and `.data/extract_<date>.json` with every answer.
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
from backend.core.config import Settings  # noqa: E402
from backend.eval.fields import SCORED, accuracy, overall  # noqa: E402
from backend.extract.lead import extract  # noqa: E402


def load_inputs(args) -> dict[str, str]:
    """Note id -> text: the script lines or one ASR run's output."""
    if args.wer_json:
        report = json.loads(Path(args.wer_json).read_text(encoding="utf-8"))
        run = next(
            r
            for r in report["runs"]
            if r["model"] == args.run
            and r.get("language", "") == args.language
            and r["setting"] == args.setting
        )
        return {n["id"]: n["text"] for n in run["per_note"]}
    rows = (FOLDER / "voice_references.tsv").read_text(encoding="utf-8").splitlines()[1:]
    return dict(line.split("\t", 1) for line in rows if line.strip())


def main(argv: list[str] | None = None) -> int:
    """Run the extractors, score them, print and save."""
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--providers", nargs="+", default=["gemini", "ollama"])
    ap.add_argument("--ollama-model", default=None)
    ap.add_argument("--gemini-model", default=None)
    ap.add_argument("--wer-json", default=None)
    ap.add_argument("--run", default="gemini-3.5-transcribe")
    ap.add_argument("--language", default="roman")
    ap.add_argument("--setting", default="prompt")
    args = ap.parse_args(argv)

    settings = Settings()
    update = {}
    if args.ollama_model:
        update["ollama_model"] = args.ollama_model
    if args.gemini_model:
        update["gemini_model"] = args.gemini_model
    settings = settings.model_copy(update=update)
    gold = {
        g["id"]: g
        for g in map(
            json.loads,
            (FOLDER / "extraction_references.jsonl").read_text(encoding="utf-8").splitlines(),
        )
    }
    texts = load_inputs(args)
    source = f"{args.run} transcripts" if args.wer_json else "reference text"
    report = {"date": datetime.now().isoformat(timespec="seconds"), "input": source, "runs": []}
    for provider in args.providers:
        model = settings.gemini_model if provider == "gemini" else settings.ollama_model
        answers, times, failures = {}, [], 0
        for i, text in texts.items():
            t0 = time.perf_counter()
            try:
                ex = extract(settings, text, providers=[provider])
                answers[i] = ex.lead.model_dump(mode="json") | {"confidence": ex.confidence}
            except ModelError as e:
                failures += 1
                answers[i] = {"error": str(e)}
            times.append(time.perf_counter() - t0)
        table = accuracy((answers[i], gold[i]) for i in texts)
        report["runs"].append(
            {
                "provider": provider,
                "model": model,
                "accuracy": overall(table),
                "fields": {f: list(v) for f, v in table.items()},
                "failures": failures,
                "median_s": sorted(times)[len(times) // 2],
                "answers": answers,
            }
        )
    print(f"input: {source}, {len(texts)} notes")
    print(
        f"{'provider':<9}{'model':<20}{'overall':>8}  "
        + " ".join(f"{f[:8]:>8}" for f in SCORED)
        + f"{'median s':>10}{'fail':>5}"
    )
    for r in report["runs"]:
        cells = " ".join(f"{r['fields'][f][0]:>4}/{r['fields'][f][1]:<3}" for f in SCORED)
        print(
            f"{r['provider']:<9}{r['model']:<20}{r['accuracy']:>8.3f}  {cells}"
            f"{r['median_s']:>10.2f}{r['failures']:>5}"
        )
    out = FOLDER / ".data" / f"extract_{datetime.now():%Y%m%d_%H%M%S}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(json.dumps(report, indent=2, ensure_ascii=False).encode("utf-8"))
    print(f"saved {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
