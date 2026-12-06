import pytest
from pydantic import ValidationError

from backend.core.config import (
    ASRProvider,
    Device,
    LLMProvider,
    ModelMode,
    Settings,
    resolve_auto,
)
from backend.core.hardware import Hardware, detect_gpu, detect_ollama_models


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    """Tests must not see the developer's real DF_* variables."""
    import os

    for key in list(os.environ):
        if key.startswith("DF_"):
            monkeypatch.delenv(key)


def make(**env) -> Settings:
    return Settings(_env_file=None, **env)


def test_auto_is_default_and_unresolved_auto_behaves_like_local():
    s = make()
    assert s.model_mode is ModelMode.AUTO
    assert s.llm is LLMProvider.OLLAMA and s.llm_model == "qwen3.5:9b"
    assert s.asr is ASRProvider.WHISPER and s.asr_model == "small"


RTX = {"gpu_name": "NVIDIA GeForce RTX 3060", "vram_gb": 12.0}


def resolved(hw: Hardware, **env) -> Settings:
    s = make(**env)
    return s.model_copy(update=resolve_auto(s, hw))


def test_auto_big_gpu_with_qwen_runs_everything_local():
    s = resolved(Hardware(**RTX, ollama_models=frozenset({"qwen3.5:9b"})))
    assert s.model_mode is ModelMode.LOCAL and s.llm_model == "qwen3.5:9b"
    assert s.asr_model == "small" and s.whisper_device is Device.CUDA
    assert "everything local" in s.auto_reason


def test_auto_without_gpu_but_with_key_goes_cloud():
    s = resolved(Hardware(ollama_models=frozenset({"qwen3:1.7b"})), gemini_api_key="k")
    assert s.model_mode is ModelMode.CLOUD and s.llm is LLMProvider.GEMINI
    assert "no NVIDIA GPU" in s.auto_reason


def test_auto_small_gpu_counts_as_no_big_gpu():
    s = resolved(
        Hardware(
            gpu_name="GTX 1650", vram_gb=4.0, ollama_models=frozenset({"qwen3.5:9b", "qwen3:1.7b"})
        )
    )
    assert s.llm_model == "qwen3:1.7b" and s.whisper_device is Device.CPU


def test_auto_without_gpu_or_key_uses_small_local_model():
    s = resolved(Hardware(ollama_models=frozenset({"qwen3:1.7b"})))
    assert s.model_mode is ModelMode.LOCAL
    assert s.llm_model == "qwen3:1.7b" and s.asr_model == "small"
    assert s.whisper_device is Device.CPU


def test_auto_with_nothing_says_what_to_install():
    s = resolved(Hardware())
    assert "ollama pull qwen3:1.7b" in s.auto_reason and "DF_GEMINI_API_KEY" in s.auto_reason


def test_df_gpu_off_hides_the_gpu(monkeypatch):
    monkeypatch.setenv("DF_GPU", "off")
    assert detect_gpu() == (None, 0.0)


def test_unreachable_ollama_is_none():
    assert detect_ollama_models("http://127.0.0.1:9", timeout=0.5) is None


def test_cloud_mode_without_key_fails_loudly():
    with pytest.raises(ValidationError, match="DF_GEMINI_API_KEY"):
        make(model_mode="cloud")


def test_cloud_mode_routes_both_sides_to_gemini():
    s = make(model_mode="cloud", gemini_api_key="test-key-123")
    assert s.llm is LLMProvider.GEMINI and s.asr is ASRProvider.GEMINI
    assert s.llm_model == s.gemini_model


def test_one_side_override_keeps_the_other_local():
    s = make(llm_provider="gemini", gemini_api_key="k")
    assert s.llm is LLMProvider.GEMINI
    assert s.asr is ASRProvider.WHISPER


def test_env_vars_are_read_with_df_prefix(monkeypatch):
    monkeypatch.setenv("DF_OLLAMA_MODEL", "qwen3:1.7b")
    monkeypatch.setenv("OLLAMA_MODEL", "should-be-ignored")
    assert make().ollama_model == "qwen3:1.7b"


def test_folder_env_file_overrides_root_env_file(tmp_path):
    root_env = tmp_path / "root.env"
    folder_env = tmp_path / "folder.env"
    root_env.write_text("DF_OLLAMA_MODEL=from-root\nDF_WHISPER_MODEL=small\n")
    folder_env.write_text("DF_OLLAMA_MODEL=from-folder\n")
    s = Settings(_env_file=(root_env, folder_env))
    assert s.ollama_model == "from-folder"
    assert s.whisper_model == "small"  # untouched keys still come from root


def test_bad_mode_value_is_rejected():
    with pytest.raises(ValidationError):
        make(model_mode="turbo")


def test_public_summary_never_contains_the_key():
    s = make(model_mode="cloud", gemini_api_key="super-secret-value")
    summary = s.public_summary()
    assert "super-secret-value" not in str(summary)
    assert summary["gemini_key_set"] is True


def test_auto_with_key_and_big_gpu_puts_gemini_first_with_full_local_fallback():
    # week 4 decision (DECISIONS 37): Gemini wins on our notes, so a key beats a big GPU
    s = resolved(Hardware(**RTX, ollama_models=frozenset({"qwen3.5:9b"})), gemini_api_key="k")
    assert s.model_mode is ModelMode.CLOUD and s.llm_order == ["gemini", "ollama"]
    assert s.ollama_model == "qwen3.5:9b" and s.whisper_device is Device.CUDA
    assert "fallback Ollama qwen3.5:9b" in s.auto_reason
