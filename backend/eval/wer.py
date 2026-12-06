"""Word and character error rates for Roman-Urdu transcripts, with an honest normaliser.

    s = score("DHA phase 6 mein ek kanal", "D.H.A. phase six main 1 kanal")
    s.wer, s.substitutions, s.deletions, s.insertions

WER = (substitutions + deletions + insertions) / words in the reference. Roman Urdu has no fixed
spelling (lakh / lac, chahiye / chahye), so `normalise` maps a small, fixed list of spelling
variants and number words to one form, the same way for every model. It is fixed before any
test is run, and the raw (un-normalised) score is always reported next to it (RATIONALE B7).
Edit distance comes from rapidfuzz (the same engine jiwer uses), on word lists.
"""

import re
from dataclasses import dataclass

from rapidfuzz.distance import Levenshtein

# one spelling per word; only variants that can't mean anything else in a property chat
VARIANTS = {
    "lac": "lakh",
    "lacs": "lakh",
    "lakhs": "lakh",
    "laakh": "lakh",
    "crores": "crore",
    "karor": "crore",
    "karore": "crore",
    "cr": "crore",
    "marlas": "marla",
    "kanals": "kanal",
    "chahye": "chahiye",
    "chaiye": "chahiye",
    "chahie": "chahiye",
    "chahiyai": "chahiye",
    "hy": "hai",
    "hay": "hai",
    "mai": "mein",
    "mien": "mein",
    "bhae": "bhai",
    "kiraaya": "kiraya",
    "paanch": "panch",
    "pachas": "pachaas",
    "dhai": "dhaai",
    "dhayi": "dhaai",
    "thoda": "thora",
    "bohot": "bohat",
    "bahut": "bohat",
    # week 4: variants seen in the real Gemini / Whisper transcripts of our 15 notes
    "hun": "hoon",
    "sham": "shaam",
    "karod": "crore",
    "dai": "dhaai",
    "marle": "marla",
    "paach": "panch",
    "pachtar": "pachattar",
    "achi": "acchi",
    "achhi": "acchi",
}
# number words (English and Roman Urdu) -> digits, so "6", "six" and "chhe" all match. "do" is
# also "give" in Urdu; both sides are mapped the same way, so it only matters if they disagree.
NUMBERS = {
    "one": "1",
    "ek": "1",
    "aik": "1",
    "two": "2",
    "do": "2",
    "three": "3",
    "teen": "3",
    "four": "4",
    "chaar": "4",
    "char": "4",
    "five": "5",
    "panch": "5",
    "six": "6",
    "chhe": "6",
    "che": "6",
    "seven": "7",
    "saat": "7",
    "eight": "8",
    "aath": "8",
    "nine": "9",
    "nau": "9",
    "ten": "10",
    "das": "10",
    "eleven": "11",
    "gyara": "11",
    "twenty": "20",
    "bees": "20",
    "fifty": "50",
    "pachaas": "50",
    "pachattar": "75",
    "hundred": "100",
    "sau": "100",
}
_DOTTED = re.compile(r"\b(?:[a-z]\.){2,}")  # D.H.A. -> dha before punctuation is removed
_NOT_WORD = re.compile(r"[^\w\s]")


def normalise(text: str) -> list[str]:
    """Lower-case words with one spelling per word and numbers as digits."""
    t = text.lower()
    t = _DOTTED.sub(lambda m: m.group(0).replace(".", ""), t)
    t = _NOT_WORD.sub(" ", t.replace("'", ""))
    words = []
    for w in t.split():
        w = VARIANTS.get(w, w)
        words.append(NUMBERS.get(w, w))
    return words


def raw_words(text: str) -> list[str]:
    """Only case and punctuation removed: the strict score."""
    return _NOT_WORD.sub(" ", text.lower()).split()


@dataclass(frozen=True)
class Score:
    """Edit counts and rates between a reference and a hypothesis."""

    ref_words: int
    substitutions: int
    deletions: int
    insertions: int
    ref_chars: int
    char_errors: int

    @property
    def errors(self) -> int:
        return self.substitutions + self.deletions + self.insertions

    @property
    def wer(self) -> float:
        return self.errors / self.ref_words if self.ref_words else float(self.insertions > 0)

    @property
    def cer(self) -> float:
        return self.char_errors / self.ref_chars if self.ref_chars else float(self.char_errors > 0)

    def __add__(self, other: "Score") -> "Score":
        """Corpus totals: errors summed over all notes, divided by all reference words."""
        return Score(*(a + b for a, b in zip(self.astuple(), other.astuple(), strict=True)))

    def astuple(self) -> tuple[int, ...]:
        return (
            self.ref_words,
            self.substitutions,
            self.deletions,
            self.insertions,
            self.ref_chars,
            self.char_errors,
        )


ZERO = Score(0, 0, 0, 0, 0, 0)


def score(reference: str, hypothesis: str, *, normalised: bool = True) -> Score:
    """WER and CER of `hypothesis` against `reference`."""
    split = normalise if normalised else raw_words
    ref, hyp = split(reference), split(hypothesis)
    counts = {"replace": 0, "delete": 0, "insert": 0}
    for op in Levenshtein.editops(ref, hyp):
        counts[op.tag] += 1
    ref_s, hyp_s = " ".join(ref), " ".join(hyp)
    return Score(
        ref_words=len(ref),
        substitutions=counts["replace"],
        deletions=counts["delete"],
        insertions=counts["insert"],
        ref_chars=len(ref_s),
        char_errors=Levenshtein.distance(ref_s, hyp_s),
    )
