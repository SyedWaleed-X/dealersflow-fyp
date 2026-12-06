"""All runtime settings in one place, read from env vars / .env files.

Two .env files are read, later wins:
  1. <repo root>/.env       shared by every week folder (put GEMINI_API_KEY here once)
  2. <this folder>/.env     per-folder override, optional

Every variable has the DF_ prefix so nothing clashes with other projects'
env vars (a global DATABASE_URL, for example).

The one switch most people touch is DF_MODEL_MODE:
  auto  -> (default) look at this PC and pick one of the below, see resolve_auto()
  local -> Qwen through Ollama for extraction, Whisper on this machine for speech
  cloud -> Gemini for both (needs DF_GEMINI_API_KEY)
DF_LLM_PROVIDER / DF_ASR_PROVIDER override one side only, e.g. local Whisper
with cloud Gemini extraction on a laptop that can't fit Qwen.
"""

from enum import StrEnum
from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from backend.core.hardware import Hardware, detect

FOLDER = Path(__file__).resolve().parents[2]


def _repo_root(start: Path) -> Path:
    for parent in (start, *start.parents):  # start itself = flat export layout
        if (parent / "pyproject.toml").is_file():
            return parent
    return start


REPO_ROOT = _repo_root(FOLDER)


class ModelMode(StrEnum):
    """auto picks from the hardware; local or cloud force one side."""

    AUTO = "auto"
    LOCAL = "local"
    CLOUD = "cloud"


class LLMProvider(StrEnum):
    """Who extracts leads: Ollama (local) or Gemini (cloud)."""

    OLLAMA = "ollama"
    GEMINI = "gemini"


class ASRProvider(StrEnum):
    """Who transcribes: Whisper (local) or Gemini (cloud)."""

    WHISPER = "whisper"
    GEMINI = "gemini"


class Device(StrEnum):
    """Where Whisper runs: auto, cuda or cpu."""

    AUTO = "auto"  # cuda if a working GPU is found at load time, else cpu
    CUDA = "cuda"
    CPU = "cpu"


class Settings(BaseSettings):
    """Every runtime setting, read from DF_* env vars and the .env files."""

    model_config = SettingsConfigDict(
        env_prefix="DF_",
        env_file=(REPO_ROOT / ".env", FOLDER / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    model_mode: ModelMode = ModelMode.AUTO
    llm_provider: LLMProvider | None = None
    asr_provider: ASRProvider | None = None

    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "qwen3.5:9b"
    ollama_lite_model: str = "qwen3:1.7b"  # auto mode on PCs without a big GPU

    gemini_api_key: SecretStr | None = None
    # week 4, measured on our 15 real notes (RATIONALE B9, C5): 3.5 Flash-Lite transcribes Roman
    # Urdu at WER 0.090 in ~1.5 s; 3.1 Flash-Lite extracts fields at 0.990 (reference text) /
    # 0.981 (from Gemini transcripts). Two different models on purpose: the free tier allows
    # 15 requests a minute PER MODEL, so splitting them doubles the notes per minute. The big
    # Flash models queued 20-90 s per call that day.
    gemini_model: str = "gemini-3.1-flash-lite"
    gemini_asr_model: str = "gemini-3.5-flash-lite"

    # week 4: on our notes small + English + vocab prompt (WER 0.341) beat large-v3-turbo (0.596);
    # Whisper never writes Roman Urdu by itself, "en" keeps it in Latin letters
    whisper_model: str = "small"
    whisper_lite_model: str = "small"  # auto mode on CPU-only PCs
    whisper_language: str | None = "en"
    whisper_device: Device = Device.AUTO
    min_vram_gb: float = 8.0  # below this, auto mode won't load the big local models
    auto_reason: str = ""  # filled by resolve_auto, shown in the dashboard

    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/dealersflow_fyp"
    models_dir: Path = REPO_ROOT / ".models"
    # runtime files of this folder (gitignored): workflow checkpoints, normalized audio
    data_dir: Path = FOLDER / ".data"
    max_upload_mb: int = 25
    # any localhost port, because the launcher moves to 3001, 3002... when 3000 is busy
    cors_origin_regex: str = r"http://(localhost|127\.0\.0\.1)(:\d+)?"

    @property
    def llm(self) -> LLMProvider:
        if self.llm_provider:
            return self.llm_provider
        return LLMProvider.GEMINI if self.model_mode is ModelMode.CLOUD else LLMProvider.OLLAMA

    @property
    def asr(self) -> ASRProvider:
        if self.asr_provider:
            return self.asr_provider
        return ASRProvider.GEMINI if self.model_mode is ModelMode.CLOUD else ASRProvider.WHISPER

    @property
    def llm_model(self) -> str:
        return self.ollama_model if self.llm is LLMProvider.OLLAMA else self.gemini_model

    @property
    def asr_model(self) -> str:
        return self.whisper_model if self.asr is ASRProvider.WHISPER else self.gemini_asr_model

    @property
    def llm_order(self) -> list[str]:
        """Extraction providers to try, best first: the chosen one, then the other as fallback."""
        other = LLMProvider.OLLAMA if self.llm is LLMProvider.GEMINI else LLMProvider.GEMINI
        fallback = [other.value] if other is LLMProvider.OLLAMA or self.has_gemini_key else []
        return [self.llm.value, *fallback]

    @property
    def asr_order(self) -> list[str]:
        """Speech providers to try, best first. Whisper is always the offline fallback."""
        if self.asr is ASRProvider.GEMINI:
            return ["gemini", "whisper"]
        return ["whisper", "gemini"] if self.has_gemini_key else ["whisper"]

    @model_validator(mode="after")
    def _gemini_needs_key(self) -> "Settings":
        uses_gemini = self.llm is LLMProvider.GEMINI or self.asr is ASRProvider.GEMINI
        if uses_gemini and not self.has_gemini_key:
            raise ValueError(
                "Gemini is selected (DF_MODEL_MODE=cloud or a DF_*_PROVIDER=gemini) but "
                "DF_GEMINI_API_KEY is empty. Put it in the repo-root .env, or switch to local."
            )
        return self

    def public_summary(self) -> dict:
        """Safe to send to the browser: no keys, no DB password."""
        return {
            "model_mode": self.model_mode.value,
            "llm": {"provider": self.llm.value, "model": self.llm_model},
            "asr": {
                "provider": self.asr.value,
                "model": self.asr_model,
                "device": self.whisper_device.value if self.asr is ASRProvider.WHISPER else None,
            },
            "gemini_key_set": bool(self.gemini_api_key),
            "llm_order": self.llm_order,
            "asr_order": self.asr_order,
            "auto_reason": self.auto_reason,
        }

    @property
    def has_gemini_key(self) -> bool:
        return bool(self.gemini_api_key and self.gemini_api_key.get_secret_value())


def resolve_auto(s: Settings, hw: Hardware) -> dict:
    """Pick concrete models for DF_MODEL_MODE=auto. Returns the fields to change.

    1. Gemini key set              -> cloud first, local models as the fallback (week 4: on our
                                      15 real notes Gemini wins speech and extraction, B9/C5)
    2. NVIDIA GPU with >= min_vram_gb and the big Qwen pulled -> full local (offline)
    3. small Qwen pulled in Ollama -> local lite, Whisper small on CPU
    4. nothing usable              -> local lite + what to install
    """
    big_gpu = hw.gpu_name is not None and hw.vram_gb >= s.min_vram_gb
    gpu = f"{hw.gpu_name} {hw.vram_gb:g} GB" if hw.gpu_name else "no NVIDIA GPU"
    lite = {
        "model_mode": ModelMode.LOCAL,
        "ollama_model": s.ollama_lite_model,
        "whisper_model": s.whisper_lite_model if not big_gpu else s.whisper_model,
        "whisper_device": Device.CUDA if big_gpu else Device.CPU,
    }
    full_local = big_gpu and hw.has_model(s.ollama_model)
    if s.has_gemini_key:
        backup = (
            {"whisper_device": Device.CUDA}
            if full_local
            else {k: v for k, v in lite.items() if k != "model_mode"}
        )
        model = s.ollama_model if full_local else s.ollama_lite_model
        return backup | {
            "model_mode": ModelMode.CLOUD,
            "auto_reason": f"Gemini key set -> Gemini first; {gpu}, fallback Ollama {model}",
        }
    if full_local:
        return {
            "model_mode": ModelMode.LOCAL,
            "whisper_device": Device.CUDA,
            "auto_reason": f"{gpu} + Ollama {s.ollama_model} -> everything local",
        }
    if hw.has_model(s.ollama_lite_model):
        return lite | {"auto_reason": f"{gpu}, no Gemini key -> small local model"}
    return lite | {
        "auto_reason": (
            f"{gpu}, no Gemini key, Ollama model missing. Fix one: put DF_GEMINI_API_KEY in "
            f".env, or install Ollama and run `ollama pull {s.ollama_lite_model}`"
        )
    }


@lru_cache
def get_settings() -> Settings:
    """The settings for this process, with auto mode resolved (cached)."""
    s = Settings()
    if s.model_mode is ModelMode.AUTO:
        s = s.model_copy(update=resolve_auto(s, detect(s.ollama_url)))
    return s
