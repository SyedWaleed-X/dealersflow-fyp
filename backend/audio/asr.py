"""One call the workflow uses for speech: try each ASR provider in order until one answers.

    rec, attempts = transcribe_note(settings, src=Path("note.ogg"), wav=Path("note.16k.wav"),
                                    duration_s=6.2)
    rec.provider     # "gemini" or "whisper"
    attempts         # ["gemini: HTTP 503 ...", "whisper: ok in 812 ms"]  (shown on the timeline)

Order comes from settings.asr_order (Gemini first when a key exists, Whisper always last, so
an offline PC still gets a transcript). Whisper runs with the settings our notes favoured:
English output (Latin letters) + the vocabulary prompt + tuned VAD + no carry-over
(WER 0.305 on our notes; scripts/vad_eval.py).
"""

from functools import lru_cache
from pathlib import Path

from backend.ai.gemini import ModelError
from backend.audio.gemini_asr import transcribe_gemini
from backend.audio.transcribe import (
    NO_CARRY,
    VAD_TUNED,
    LoadedModel,
    TranscribeError,
    load,
    transcribe,
)
from backend.audio.vocab import build_prompt, whisper_token_counter
from backend.workflow.state import TranscriptRecord


@lru_cache(maxsize=2)
def _whisper(name: str, device: str, models_dir: Path) -> LoadedModel:
    # loading takes seconds; one copy per process, shared by every note
    return load(name, device=device, models_dir=models_dir)


@lru_cache(maxsize=1)
def _prompt(models_dir: Path) -> str:
    return build_prompt(whisper_token_counter(models_dir))


def whisper_note(settings, wav: Path) -> TranscriptRecord:
    """The local path: Whisper on this PC with our measured settings."""
    m = _whisper(settings.whisper_model, settings.whisper_device.value, settings.models_dir)
    return transcribe(
        m,
        wav,
        language=settings.whisper_language,
        initial_prompt=_prompt(settings.models_dir),
        vad=VAD_TUNED,
        **NO_CARRY,
    )


def transcribe_note(
    settings, *, src: Path, wav: Path, duration_s: float, providers: list[str] | None = None
) -> tuple[TranscriptRecord, list[str]]:
    """First provider that answers wins. ModelError (retryable if any failure was) if none."""
    attempts: list[str] = []
    retryable = False
    for provider in providers or settings.asr_order:
        try:
            if provider == "gemini":
                rec = transcribe_gemini(settings, src, duration_s=duration_s)
            else:
                rec = whisper_note(settings, wav)
        except ModelError as e:
            attempts.append(f"gemini: {e}")
            retryable = retryable or e.retryable
            continue
        except TranscribeError as e:
            attempts.append(f"whisper: {e}")
            continue
        if not rec.text.strip():
            attempts.append(f"{provider}: empty transcript")
            continue
        attempts.append(f"{provider}: ok in {round(rec.decode_s * 1000)} ms")
        return rec, attempts
    raise ModelError(
        "no speech provider worked: " + "; ".join(attempts), retryable=retryable, provider="asr"
    )
