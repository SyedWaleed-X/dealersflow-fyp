"""Faster-Whisper decoding on the CPU or the NVIDIA GPU (week 2).

    m = load("large-v3-turbo", device="auto")   # cuda + float16 with a GPU, else cpu + int8
    rec = transcribe(m, Path("note.16k.wav"))   # -> TranscriptRecord (agreed with Rehan)

Input is the 16 kHz mono WAV from normalize.py. Models download once into <repo>/.models.
The automatic CUDA -> CPU fallback when the GPU fails mid-run is week 8; here "auto" only
decides at load time and an explicit "cuda" without a GPU is a clear error.
"""

import importlib.util
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import ctranslate2
from faster_whisper import WhisperModel

from backend.workflow.state import TranscriptRecord, TranscriptSegment

# defaults per device: float16 is what the RTX 3060 tensor cores are fast at, int8 keeps CPU
# decoding usable on a laptop
COMPUTE_TYPE = {"cuda": "float16", "cpu": "int8"}


class TranscribeError(RuntimeError):
    """The model could not load or decode. The message says what to do next."""


def add_cuda_dll_dirs() -> list[Path]:
    """Let Windows find cuBLAS 12 for CTranslate2.

    CTranslate2 4.x is built for CUDA 12 and ships its own cuDNN 9 DLL, but not cuBLAS. Our
    torch is the CUDA 13 build, so its cublas64_13.dll doesn't help. The nvidia-cublas-cu12
    wheel (train group) has cublas64_12.dll under site-packages/nvidia/cublas/bin.
    """
    if sys.platform != "win32":
        return []
    spec = importlib.util.find_spec("nvidia")
    found = []
    for base in (spec.submodule_search_locations or []) if spec else []:
        for sub in ("cublas", "cudnn", "cuda_runtime"):
            d = Path(base) / sub / "bin"
            if d.is_dir():
                os.add_dll_directory(str(d))
                # CTranslate2 loads cuBLAS lazily with LoadLibrary, which also searches PATH
                os.environ["PATH"] = f"{d}{os.pathsep}{os.environ.get('PATH', '')}"
                found.append(d)
    return found


def cublas_loadable() -> bool:
    """Is the CUDA 12 cuBLAS library loadable? CTranslate2 needs it for every GPU decode."""
    import ctypes

    name = "cublas64_12.dll" if sys.platform == "win32" else "libcublas.so.12"
    try:
        ctypes.CDLL(name)
    except OSError:
        return False
    return True


def cuda_devices() -> int:
    """GPUs CTranslate2 can really use.

    A visible NVIDIA GPU is not enough: without cuBLAS 12 (the nvidia-cublas-cu12 package in the
    `train` group, skipped on PCs set up with DF_GPU=off) every decode fails with "cublas64_12.dll
    is not found". Then this returns 0 and auto mode uses the CPU instead of crashing.
    """
    add_cuda_dll_dirs()
    count = ctranslate2.get_cuda_device_count()
    return count if count and cublas_loadable() else 0


def pick_device(requested: str, cuda_devices: int) -> str:
    """auto -> cuda when CTranslate2 sees a GPU, else cpu. Pure, so it is easy to test."""
    if requested == "auto":
        return "cuda" if cuda_devices > 0 else "cpu"
    if requested == "cuda" and cuda_devices == 0:
        raise TranscribeError(
            "DF_WHISPER_DEVICE=cuda but no usable CUDA GPU (none found, or cuBLAS 12 missing: "
            "run RUN_ME without DF_GPU=off so it installs the GPU packages). Use auto or cpu, "
            "or check `nvidia-smi` and the NVIDIA driver."
        )
    if requested not in COMPUTE_TYPE:
        raise TranscribeError(f"unknown device '{requested}', use auto, cuda or cpu")
    return requested


@dataclass
class LoadedModel:
    """A loaded Whisper model with the device and precision it really got."""

    model: WhisperModel
    name: str
    device: str
    compute_type: str
    load_s: float


# Silero VAD for short voice notes (faster-whisper VadOptions names). The defaults are made for
# long recordings (2 s of silence before a cut, 400 ms padding); a 5-15 s WhatsApp note has
# short pauses, so we cut on 500 ms and pad less, and listen for quieter speech (0.35).
# scripts/vad_eval.py has the numbers (small: WER 0.341 -> 0.305 with NO_CARRY below).
VAD_TUNED = {"threshold": 0.35, "min_silence_duration_ms": 500, "speech_pad_ms": 200}
# Don't feed one window's text into the next, and refuse 3-word repeats: this is what stops
# large-v3-turbo's runaway "I I I ..." (insertions 43 -> 11, WER 0.740 -> 0.471, 4x faster).
NO_CARRY = {"condition_on_previous_text": False, "no_repeat_ngram_size": 3}


def load(
    name: str,
    device: str = "auto",
    compute_type: str | None = None,
    models_dir: Path | None = None,
) -> LoadedModel:
    """Load a faster-whisper model on the best available device (CUDA, else CPU)."""
    add_cuda_dll_dirs()
    chosen = pick_device(device, cuda_devices())
    ctype = compute_type or COMPUTE_TYPE[chosen]
    t0 = time.perf_counter()
    try:
        model = WhisperModel(
            name,
            device=chosen,
            compute_type=ctype,
            download_root=str(models_dir) if models_dir else None,
        )
    except (RuntimeError, ValueError, OSError) as e:
        raise TranscribeError(
            f"could not load Whisper '{name}' on {chosen}/{ctype}: {e}. First run needs "
            "internet to download the model; on GPU, cublas64_12.dll comes from the "
            "nvidia-cublas-cu12 package (uv sync with the train group)."
        ) from e
    return LoadedModel(model, name, chosen, ctype, time.perf_counter() - t0)


def transcribe(
    m: LoadedModel,
    wav: Path,
    *,
    language: str | None = None,
    initial_prompt: str | None = None,
    hotwords: str | None = None,
    beam_size: int = 5,
    vad: dict | None = None,
    condition_on_previous_text: bool = True,
    no_repeat_ngram_size: int = 0,
) -> TranscriptRecord:
    """Decode one WAV. language=None lets Whisper detect it (it reports what it heard).
    initial_prompt steers the first 30 s window only; hotwords is added to every window
    (backend/audio/vocab.py builds both from the same vocabulary).
    vad: Silero VAD options (faster-whisper VadOptions names, e.g. VAD_TUNED) to cut silence
    before decoding; None = off. Week 4 scripts/vad_eval.py measured which settings help."""
    t0 = time.perf_counter()
    try:
        segments, info = m.model.transcribe(
            str(wav),
            language=language,
            initial_prompt=initial_prompt,
            hotwords=hotwords,
            beam_size=beam_size,
            vad_filter=vad is not None,
            vad_parameters=vad,
            condition_on_previous_text=condition_on_previous_text,
            no_repeat_ngram_size=no_repeat_ngram_size,
        )
        segs = [  # faster-whisper decodes lazily: the work happens while iterating
            TranscriptSegment(
                start_s=round(s.start, 2),
                end_s=round(s.end, 2),
                text=s.text.strip(),
                avg_logprob=round(s.avg_logprob, 3),
                no_speech_prob=round(s.no_speech_prob, 3),
            )
            for s in segments
        ]
    except RuntimeError as e:  # CUDA OOM / missing DLL surface here, not at load
        raise TranscribeError(f"decoding {wav.name} on {m.device} failed: {e}") from e
    return TranscriptRecord(
        text=" ".join(s.text for s in segs).strip(),
        language=info.language,
        language_prob=round(info.language_probability, 3),
        duration_s=round(info.duration, 2),
        segments=segs,
        model=m.name,
        device=m.device,
        compute_type=m.compute_type,
        decode_s=round(time.perf_counter() - t0, 3),
    )
