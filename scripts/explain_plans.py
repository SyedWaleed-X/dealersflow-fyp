"""EXPLAIN ANALYZE of the queries the app really runs, at a volume a busy dealer reaches.

    uv run python scripts/explain_plans.py                  # 20k notes/leads, 50k tasks
    uv run python scripts/explain_plans.py --notes 100000

Works in a throwaway database (dealersflow_test_explain_<pid>, dropped at the end) filled with
placeholder rows. They exist only to give the planner realistic table sizes: they are never
listings, never in a dataset, and the database is deleted afterwards. For each query: the
plan's top node, whether our index is used, planning + execution time, shared buffers hit.
Results also go to `.data/explain_<date>.json` (numbers for NOTES.md / REPORT.md).
"""

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path

FOLDER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(FOLDER))

from backend.core.config import Settings  # noqa: E402
from backend.db import schema  # noqa: E402
from backend.workflow.tasks import CLAIM_SQL  # noqa: E402

FILL = """
INSERT INTO voice_note (id, sha256, source, bytes, duration_s, audio_path, wav_path, thread_id,
                        status, received_at)
SELECT 'note-' || lpad(to_hex(g), 12, '0'), md5(g::text) || md5((g + 1)::text), 'upload', 9000, 8,
       'x.ogg', 'x.wav', 'voice-' || g,
       (ARRAY['saved','saved','saved','needs_review','failed'])[1 + g % 5],
       now() - make_interval(mins => g)
FROM generate_series(1, %(n)s) g;
INSERT INTO lead (note_id, message_type, intent, property_type, society, area_marla, price_pkr,
                  extractor, status, confirmed_at, created_at)
SELECT id, 'lead', (ARRAY['buy','sell','rent','rent_out'])[1 + i % 4]::lead_intent,
       (ARRAY['house','plot','flat','commercial'])[1 + i % 4]::property_kind,
       (ARRAY['DHA','Bahria Town','Johar Town','Gulberg','Model Town','Valencia'])[1 + i % 6],
       5 + i % 20, 1000000 * (1 + i % 90), 'placeholder',
       CASE WHEN i % 10 = 0 THEN 'needs_review' ELSE 'confirmed' END,
       CASE WHEN i % 10 = 0 THEN NULL ELSE now() END, received_at
FROM (SELECT id, received_at, row_number() OVER () AS i FROM voice_note) s;
INSERT INTO run_event (note_id, node, status, ms)
SELECT id, node, 'ok', 100
FROM voice_note, unnest(ARRAY['transcribe','extract','validate','save']) node;
INSERT INTO task (kind, payload, status, attempts, started_at, finished_at, run_after)
SELECT 'transcribe', '{}', CASE WHEN g %% 500 = 0 THEN 'queued' ELSE 'done' END,
       CASE WHEN g %% 500 = 0 THEN 0 ELSE 1 END,
       CASE WHEN g %% 500 = 0 THEN NULL ELSE now() END,
       CASE WHEN g %% 500 = 0 THEN NULL ELSE now() END, now() - interval '1 minute'
FROM generate_series(1, %(tasks)s) g;
ANALYZE;
"""

QUERIES = {
    "notes list (newest 50)": (
        "SELECT n.id, n.status, l.summary FROM voice_note n LEFT JOIN lead l ON l.note_id = n.id "
        "ORDER BY n.received_at DESC, n.id LIMIT 50",
        "voice_note_received_idx",
    ),
    "review queue (needs_review)": (
        "SELECT * FROM lead WHERE status = 'needs_review' ORDER BY created_at DESC, id DESC "
        "LIMIT 100",
        "lead_status_idx",
    ),
    "one note's timeline": (
        "SELECT node, status, ms FROM run_event WHERE note_id = 'note-000000000064' ORDER BY id",
        "run_event_note_idx",
    ),
    "leads in a society (matching filter)": (
        "SELECT id FROM lead WHERE lower(society) = 'dha' AND property_type = 'plot' "
        "AND message_type = 'lead'",
        "lead_society_idx",
    ),
    "worker claim (SKIP LOCKED)": (CLAIM_SQL, "task_queued_idx"),
}


def walk(plan: dict):
    """Every node of an EXPLAIN plan tree."""
    yield plan
    for child in plan.get("Plans", []):
        yield from walk(child)


def main(argv: list[str] | None = None) -> int:
    """Fill a throwaway DB, explain each query, drop the DB."""
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--notes", type=int, default=20_000)
    ap.add_argument("--tasks", type=int, default=50_000)
    args = ap.parse_args(argv)
    base = schema.sync_dsn(Settings().database_url)
    dsn = schema.with_database(base, f"dealersflow_test_explain_{os.getpid()}")
    schema.ensure_database(dsn)
    rows = []
    try:
        schema.apply(dsn)
        with schema.connect(dsn) as c:
            c.execute(
                FILL.replace("%(n)s", str(args.notes))
                .replace("%(tasks)s", str(args.tasks))
                .replace("%%", "%")
            )
            for name, (sql, index) in QUERIES.items():
                with c.transaction():  # the claim query updates a row: roll it back
                    plan = c.execute(
                        f"EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) {sql}", {"kinds": ["transcribe"]}
                    ).fetchone()[0][0]
                    c.execute("ROLLBACK")
                used = sorted(
                    {n.get("Index Name") for n in walk(plan["Plan"]) if n.get("Index Name")}
                )
                rows.append(
                    {
                        "query": name,
                        "top": plan["Plan"]["Node Type"],
                        "indexes": used,
                        "expected": index,
                        "uses_index": index in used,
                        "plan_ms": plan["Planning Time"],
                        "exec_ms": plan["Execution Time"],
                        "buffers_hit": plan["Plan"].get("Shared Hit Blocks"),
                    }
                )
    finally:
        schema.drop_database(dsn)
    print(f"{args.notes:,} notes + leads, {4 * args.notes:,} timeline rows, {args.tasks:,} tasks")
    print(f"{'query':<38}{'index used':<26}{'plan ms':>8}{'exec ms':>9}")
    for r in rows:
        mark = r["expected"] if r["uses_index"] else f"NO ({', '.join(r['indexes']) or r['top']})"
        print(f"{r['query']:<38}{mark:<26}{r['plan_ms']:>8.2f}{r['exec_ms']:>9.2f}")
    out = FOLDER / ".data" / f"explain_{datetime.now():%Y%m%d_%H%M%S}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(json.dumps(rows, indent=2).encode("utf-8"))
    print(f"saved {out}")
    return 0 if all(r["uses_index"] for r in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
