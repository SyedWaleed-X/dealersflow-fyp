"""WER/CER on hand-counted examples, the normaliser, the vocab prompt against Whisper's real
tokenizer, and the eval script end to end (pipeline only: a synthetic voice proves the plumbing,
never accuracy)."""

import shutil

import pytest

from backend.audio import vocab
from backend.audio.synth import make_speech
from backend.core.config import Settings
from backend.eval.wer import ZERO, normalise, score

MODELS = Settings(_env_file=None).models_dir


def test_normaliser_handles_dots_dashes_numbers_and_spellings():
    assert normalise("D.H.A. Phase-6 mein EK Kanal, budget teen crores!") == [
        "dha",
        "phase",
        "6",
        "mein",
        "1",
        "kanal",
        "budget",
        "3",
        "crore",
    ]
    assert normalise("lac") == normalise("lakh") == ["lakh"]
    assert normalise("chahye") == normalise("chahiye")
    assert normalise("six") == normalise("chhe") == normalise("6")


def test_one_deletion_in_five_words_is_20_percent():
    s = score("ek kanal ka plot chahiye", "ek kanal plot chahye")
    assert (s.ref_words, s.substitutions, s.deletions, s.insertions) == (5, 0, 1, 0)
    assert s.wer == pytest.approx(0.2)


def test_raw_score_counts_spelling_as_an_error():
    s = score("ek kanal ka plot chahiye", "ek kanal plot chahye", normalised=False)
    assert (s.substitutions, s.deletions) == (1, 1)
    assert s.wer == pytest.approx(0.4)


def test_substitution_and_insertion_are_told_apart():
    s = score("das marla ghar", "das marla ka ghar hai")
    assert (s.substitutions, s.deletions, s.insertions) == (0, 0, 2)
    s = score("das marla ghar", "bees marla ghar")
    assert (s.substitutions, s.wer) == (1, pytest.approx(1 / 3))


def test_perfect_and_empty_cases():
    assert score("Gulberg 3", "gulberg three").wer == 0.0
    assert score("", "").wer == 0.0
    assert score("", "something").wer == 1.0
    assert score("plot", "").deletions == 1


def test_corpus_wer_is_total_errors_over_total_words():
    a = score("ek do teen char", "ek do teen char")  # 0 of 4
    b = score("plot", "file")  # 1 of 1
    total = ZERO + a + b
    assert total.wer == pytest.approx(1 / 5)  # not the mean of 0.0 and 1.0


def test_cer_counts_characters():
    s = score("kanal", "kanaal")
    assert s.char_errors == 1 and s.cer == pytest.approx(1 / 5)


# ---- vocab prompt --------------------------------------------------------------------------


def test_vocabulary_interleaves_kinds_and_has_no_duplicates():
    words = vocab.vocabulary()
    assert words[:3] == ["DHA", "marla", "plot"]
    assert len(words) == len(set(words))


def test_a_small_limit_cuts_from_the_end_but_keeps_the_opening():
    count = lambda text: len(text.split())  # noqa: E731  (word count stands in for tokens)
    p = vocab.build_prompt(count, limit=8)
    assert p.startswith(vocab.OPENING) and p.endswith(".")
    assert count(" " + p) <= 8 and "DHA" in p


@pytest.fixture(scope="module")
def count_tokens():
    try:
        return vocab.whisper_token_counter(MODELS, "tiny")
    except FileNotFoundError as e:
        pytest.skip(str(e))


def test_prompt_fits_whispers_window_with_the_real_tokenizer(count_tokens):
    p = vocab.build_prompt(count_tokens)
    n = count_tokens(" " + p)
    assert n <= vocab.PROMPT_TOKENS
    assert all(w in p for w in ("DHA", "Bahria Town", "marla", "kanal", "crore", "intiqal"))
    print(f"\nprompt: {n} tokens, {len(p)} chars")


# ---- eval script, end to end ---------------------------------------------------------------


def test_eval_script_runs_end_to_end_on_a_synthetic_note(tmp_path):
    """Plumbing only. The number it produces is NOT a WER result (synthetic English voice)."""
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg not on PATH")
    import scripts.wer_eval as ev

    voice = tmp_path / "voice"
    voice.mkdir()
    text = "DHA phase six mein ek kanal plot chahiye"
    if make_speech(voice / "01.ogg", text) is None:
        pytest.skip("no Windows TTS voice")
    refs = tmp_path / "refs.tsv"
    refs.write_bytes(f"id\treference\n01\t{text}\n02\tnot recorded\n".encode())
    try:
        report = ev.run(voice, refs, ["tiny"], ["auto"], "cpu", tmp_path)
    except Exception as e:  # first run without internet can't download tiny
        if "download" in str(e).lower():
            pytest.skip(str(e))
        raise
    assert report["notes"] == 1 and report["missing"] == ["02"]
    assert [r["setting"] for r in report["runs"]] == ["none", "prompt", "hotwords"]
    for r in report["runs"]:
        assert r["wer"] >= 0.0 and r["per_note"][0]["text"]
    assert "DHA" in report["prompt"]
    assert ev.table(report).splitlines()[1].startswith("model")
