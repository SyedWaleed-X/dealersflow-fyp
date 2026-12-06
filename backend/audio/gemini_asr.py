"""Voice note -> Roman-Urdu transcript with Gemini (cloud ASR next to local Whisper).

    rec = transcribe_gemini(settings, Path("01.ogg"), duration_s=6.2)   # TranscriptRecord

Measured on our 15 real notes (week 4 NOTES, RATIONALE B9): Whisper never writes Roman Urdu
(auto picks English translation, Urdu or even Hindi script), Gemini does, because we can ask
it to. The prompt is the dealer's spelling style plus our vocabulary, most important first.
Sends the original file (opus is ~10x smaller than the 16 kHz WAV).
"""

from pathlib import Path

from backend.ai.gemini import audio_part, generate
from backend.audio.vocab import SOCIETIES, TERMS, UNITS_AND_MONEY
from backend.workflow.state import TranscriptRecord

PROMPT = (
    "Transcribe this Pakistani real-estate voice note word for word in Roman Urdu: Urdu written "
    "in Latin letters, the way people type on WhatsApp (e.g. 'mujhe plot chahiye, budget teen "
    "crore hai'). Keep English words in English. Write numbers the way they are spoken, as words "
    "(teen crore, pachaas hazar, das marla). Do not translate, do not summarise, do not add "
    "anything. Spell these names and words like this: "
)


def prompt() -> str:
    """The transcription instruction with our vocabulary (same lists Whisper's prompt uses)."""
    return PROMPT + ", ".join(SOCIETIES + UNITS_AND_MONEY + TERMS) + "."


def transcribe_gemini(
    settings, path: Path, *, duration_s: float, model: str | None = None
) -> TranscriptRecord:
    """One note through Gemini. Raises gemini.ModelError (with .retryable) on failure."""
    model = model or settings.gemini_asr_model
    # transcribe models take no thinking setting; flash models get the lowest one they allow
    thinking = None if "transcribe" in model else "minimal" if "lite" in model else "low"
    text, meta = generate(
        settings, [audio_part(path), {"text": prompt()}], model=model, thinking=thinking
    )
    return TranscriptRecord(
        text=text,
        language="ur-Latn",
        duration_s=duration_s,
        model=meta.model,
        device="cloud",
        compute_type="api",
        decode_s=meta.ms / 1000,
        provider="gemini",
    )
