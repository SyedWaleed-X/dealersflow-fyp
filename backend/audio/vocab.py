"""Lahore property words that Whisper gets wrong without help, and the prompt built from them.

    prompt = build_prompt(count_tokens)          # str that fits Whisper's prompt window
    transcribe(m, wav, initial_prompt=prompt)    # or hotwords=prompt (scripts/wer_eval.py compares)

Whisper keeps only the last 223 tokens of a prompt (faster-whisper: max_length // 2 - 1), so the
prompt is built most-important-first and cut to fit with the real tokenizer, never by guessing.
The prompt is written in the spelling we want back (Roman Urdu, Latin letters), because Whisper
copies the style of its prompt.
"""

from collections.abc import Callable

PROMPT_TOKENS = 223

# Most important first: when the window is full, the tail is dropped.
SOCIETIES = [
    "DHA",
    "Bahria Town",
    "Johar Town",
    "Gulberg",
    "Model Town",
    "Wapda Town",
    "Valencia",
    "Lake City",
    "Askari",
    "Allama Iqbal Town",
    "Faisal Town",
    "Paragon City",
    "Garden Town",
    "Cantt",
    "State Life",
    "EME",
    "Izmir Town",
    "Bahria Orchard",
    "Etihad Town",
    "Central Park",
]
UNITS_AND_MONEY = ["marla", "kanal", "sq ft", "lakh", "crore", "arab", "hazar"]
TERMS = [
    "plot",
    "file",
    "possession",
    "corner",
    "park facing",
    "installments",
    "down payment",
    "registry",
    "intiqal",
    "NOC",
    "transfer",
    "token",
    "demand",
    "kiraya",
    "portion",
    "kothi",
    "commercial",
    "residential",
    "phase",
    "block",
    "sector",
    "site visit",
    "negotiable",
]
OPENING = "Property ki baat ho rahi hai:"


def vocabulary() -> list[str]:
    """Interleaved so a cut prompt still has some of each kind."""
    groups = [SOCIETIES, UNITS_AND_MONEY, TERMS]
    out: list[str] = []
    for i in range(max(map(len, groups))):
        out += [g[i] for g in groups if i < len(g)]
    return out


def build_prompt(count_tokens: Callable[[str], int], limit: int = PROMPT_TOKENS) -> str:
    """The longest prompt (opening + vocabulary, most important first) that fits `limit` tokens.
    `count_tokens` is Whisper's tokenizer (tests and the eval script pass the real one)."""
    words = vocabulary()
    prompt = OPENING
    for word in words:
        candidate = f"{prompt} {word},"
        # faster-whisper puts a space in front before tokenising, so count it the same way
        if count_tokens(" " + candidate.rstrip(",") + ".") > limit:
            break
        prompt = candidate
    return prompt.rstrip(",") + "."


def whisper_token_counter(models_dir, name: str = "tiny") -> Callable[[str], int]:
    """Token counter from a downloaded faster-whisper model's tokenizer.json (all multilingual
    Whisper sizes share the BPE vocabulary; large-v3 only adds one language token)."""
    from pathlib import Path

    from tokenizers import Tokenizer

    pattern = f"models--Systran--faster-whisper-{name}/snapshots/*/tokenizer.json"
    found = sorted(Path(models_dir).glob(pattern))
    if not found:
        raise FileNotFoundError(f"no tokenizer.json for Whisper {name} under {models_dir}")
    tok = Tokenizer.from_file(str(found[-1]))
    return lambda text: len(tok.encode(text, add_special_tokens=False).ids)
