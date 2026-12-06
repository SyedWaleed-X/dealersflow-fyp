"""Spelling guide v0: the committed document matches the scorer's tables, and the variants we
really saw in our transcripts are scored as the same word."""

import pytest

from backend.audio import spelling
from backend.eval.wer import normalise


def test_committed_guide_is_current():
    assert spelling.GUIDE.read_text(encoding="utf-8") == spelling.render(), (
        "run `uv run python -m backend.audio.spelling` to regenerate spelling_guide.md"
    )


@pytest.mark.parametrize(
    ("ref", "hyp"),
    [  # pairs from the 6 Dec 2026 runs on our 15 notes
        ("thora kam karo", "thoda kam karo"),
        ("de deta hoon", "de deta hun"),
        ("kal shaam", "kal sham"),
        ("dhaai crore", "dai karod"),
        ("paanch marla", "paach marle"),
        ("ek kanal", "aik kanal"),
        ("location bohat achi hai", "location bahut achhi hai"),
    ],
)
def test_seen_variants_score_as_the_same_word(ref, hyp):
    assert normalise(ref) == normalise(hyp)
