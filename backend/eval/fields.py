"""Field accuracy of an extracted lead against a hand label (PLAN W20 harness, pulled into week 4).

    ok = field_matches("phase", "Phase 6", "6")      # True: same phase said two ways
    table = accuracy(pairs)                           # {"society": (12, 13), ...} right/total

Comparison rules (written down so the number means the same thing every week):
  * a gold value of "?" means the label is ambiguous: the field is skipped for that note;
  * text fields compare case-insensitively after trimming; society may differ in suffix
    ("DHA" vs "DHA Lahore", "Askari" vs "Askari 11") as long as one contains the other;
  * phase compares only its identifier ("Phase 6" = "6", "Sector C" = "c", "Block J" = "J");
  * numbers must be exact (area to 0.01 marla, prices to the rupee): a near miss is a miss;
  * null vs null counts as right: saying "not mentioned" correctly is part of the job.
"""

import re
from collections.abc import Iterable

SCORED = ("message_type", "intent", "property_type", "society", "phase", "area_marla", "price_pkr")
PHASE_WORDS = re.compile(r"\b(phase|sector|block|ph)\b\.?", re.I)


def _phase_id(v: str) -> str:
    s = PHASE_WORDS.sub(" ", v).strip().lower()
    return s.split()[0] if s else ""


def field_matches(name: str, predicted, gold) -> bool:
    """Is `predicted` the same value as `gold` under the rules above?"""
    if gold is None or predicted is None:
        return gold is None and (predicted is None or predicted == "")
    if name in ("area_marla",):
        return abs(float(predicted) - float(gold)) < 0.01
    if name in ("price_pkr",):
        return int(predicted) == int(gold)
    p, g = str(predicted).strip().lower(), str(gold).strip().lower()
    if name == "phase":
        return _phase_id(p) == _phase_id(g)
    if name == "society":
        return p == g or p.startswith(g) or g.startswith(p)
    return p == g


def accuracy(pairs: Iterable[tuple[dict, dict]]) -> dict[str, tuple[int, int]]:
    """(right, total) per field over (predicted, gold) pairs; "?" gold values are skipped."""
    out = {f: [0, 0] for f in SCORED}
    for pred, gold in pairs:
        for f in SCORED:
            if gold.get(f) == "?":
                continue
            out[f][1] += 1
            out[f][0] += field_matches(f, pred.get(f), gold.get(f))
    return {f: (r, t) for f, (r, t) in out.items()}


def overall(table: dict[str, tuple[int, int]]) -> float:
    """Micro-average over all scored fields."""
    right = sum(r for r, _ in table.values())
    total = sum(t for _, t in table.values())
    return right / total if total else 0.0
