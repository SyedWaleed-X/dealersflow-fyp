"""The whole system on our 15 real notes: upload -> worker -> LangGraph -> PostgreSQL, scored.

    uv run python scripts/e2e_eval.py --api http://127.0.0.1:8000     # app must be running

Uploads every note in <repo>/.data/voice through POST /api/notes (the same call the dashboard
makes), waits for each run to settle, then scores the lead stored in PostgreSQL against
extraction_references.jsonl with the same rules as scripts/extract_eval.py, and the stored
transcript against voice_references.tsv (WER). Also reports wall time from upload to stored
lead. A note uploaded before is recognised by its sha256 and not processed again: the numbers
then come from the rows already there. Results: table + `.data/e2e_<date>.json`.
"""

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

import httpx

FOLDER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(FOLDER))

from backend.eval.fields import SCORED, accuracy, overall  # noqa: E402
from backend.eval.wer import ZERO, score  # noqa: E402

SETTLED = {"needs_review", "saved", "failed"}


def main(argv: list[str] | None = None) -> int:
    """Upload, wait, score, print and save."""
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--api", default="http://127.0.0.1:8000")
    ap.add_argument("--audio-dir", type=Path, default=FOLDER.parents[1] / ".data" / "voice")
    ap.add_argument("--timeout", type=float, default=180)
    args = ap.parse_args(argv)

    refs = dict(
        line.split("\t", 1)
        for line in (FOLDER / "voice_references.tsv").read_text(encoding="utf-8").splitlines()[1:]
        if line.strip()
    )
    gold = {
        g["id"]: g
        for g in map(
            json.loads,
            (FOLDER / "extraction_references.jsonl").read_text(encoding="utf-8").splitlines(),
        )
    }
    files = sorted(p for p in args.audio_dir.glob("*.ogg") if p.stem in refs)
    if not files:
        raise SystemExit(f"no notes named 01.ogg ... in {args.audio_dir}")
    client = httpx.Client(base_url=args.api, timeout=60)
    started: dict[str, tuple[str, float]] = {}
    for f in files:
        r = client.post(
            "/api/notes",
            files={"file": (f.name, f.read_bytes(), "audio/ogg")},
            data={"source": "whatsapp"},
        )
        r.raise_for_status()
        started[f.stem] = (r.json()["id"], time.perf_counter())
    done: dict[str, dict] = {}
    deadline = time.perf_counter() + args.timeout
    while len(done) < len(started) and time.perf_counter() < deadline:
        for i, (note_id, t0) in started.items():
            if i in done:
                continue
            n = client.get(f"/api/notes/{note_id}").json()
            if n["status"] in SETTLED:
                n["wall_s"] = round(time.perf_counter() - t0, 2)
                done[i] = n
        time.sleep(0.5)
    wer_total, rows = ZERO, []
    for i in sorted(done):
        n = done[i]
        text = (
            (n.get("transcript") or {}).get("roman_text")
            or (n.get("transcript") or {}).get("text")
            or ""
        )
        wer_total += score(refs[i], text)
        model_ms = sum(e["ms"] or 0 for e in n["events"])
        rows.append(
            {
                "id": i,
                "note": n["id"],
                "status": n["status"],
                "wall_s": n["wall_s"],
                "model_and_db_ms": model_ms,
                "lead": n.get("lead") or {},
                "providers": [
                    e["detail"].get("provider") or e["detail"].get("extractor")
                    for e in n["events"]
                    if e["node"] in ("transcribe", "extract")
                ],
                "text": text,
                "error": n.get("error"),
            }
        )
    table = accuracy((r["lead"], gold[r["id"]]) for r in rows)
    report = {
        "date": datetime.now().isoformat(timespec="seconds"),
        "notes": len(rows),
        "unfinished": sorted(set(started) - set(done)),
        "wer": round(wer_total.wer, 4),
        "field_accuracy": round(overall(table), 4),
        "fields": {f: list(v) for f, v in table.items()},
        "rows": rows,
    }
    print(f"{len(rows)} notes through the running app ({args.api})")
    print(f"{'id':<4}{'status':<14}{'wall s':>7}{'steps ms':>9}  providers / summary")
    for r in rows:
        prov = " -> ".join(p for p in r["providers"] if p)
        print(
            f"{r['id']:<4}{r['status']:<14}{r['wall_s']:>7.2f}{r['model_and_db_ms']:>9}  {prov}"
            f" | {(r['lead'].get('summary') or r['error'] or '')[:60]}"
        )
    print(f"WER of stored transcripts: {report['wer']:.3f}")
    print(
        f"field accuracy of stored leads: {report['field_accuracy']:.3f}  "
        + " ".join(f"{f}={v[0]}/{v[1]}" for f, v in report["fields"].items() if f in SCORED)
    )
    walls = sorted(r["wall_s"] for r in rows)
    if walls:
        print(
            f"upload -> stored lead: median {walls[len(walls) // 2]:.2f} s, max {walls[-1]:.2f} s"
            " (one worker, notes queued behind each other)"
        )
    out = FOLDER / ".data" / f"e2e_{datetime.now():%Y%m%d_%H%M%S}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(json.dumps(report, indent=2, ensure_ascii=False).encode("utf-8"))
    print(f"saved {out}")
    return 0 if not report["unfinished"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
