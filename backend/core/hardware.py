"""What can this PC run? Used by DF_MODEL_MODE=auto to pick local vs cloud models.

Fast on purpose (well under a second): it asks nvidia-smi for the GPU and Ollama for its
model list. No torch import. DF_GPU=off pretends there is no GPU (for testing the no-GPU path).
"""

import os
import shutil
import subprocess
from dataclasses import dataclass

import httpx


@dataclass(frozen=True)
class Hardware:
    """What this PC has: NVIDIA GPU, VRAM, Ollama models."""

    gpu_name: str | None = None
    vram_gb: float = 0.0
    ollama_models: frozenset[str] | None = None  # None = Ollama not running / not installed

    def has_model(self, name: str) -> bool:
        return self.ollama_models is not None and name in self.ollama_models


def detect_gpu() -> tuple[str | None, float]:
    """GPU name and VRAM from nvidia-smi, or (None, 0)."""
    if os.environ.get("DF_GPU", "").lower() == "off" or not shutil.which("nvidia-smi"):
        return None, 0.0
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
        ).stdout
    except (subprocess.SubprocessError, OSError):
        return None, 0.0  # driver installed but broken: treat as no GPU
    first = out.strip().splitlines()[0] if out.strip() else ""
    name, _, mib = first.rpartition(",")
    try:
        return name.strip() or None, round(float(mib) / 1024, 1)
    except ValueError:
        return None, 0.0


def detect_ollama_models(url: str, timeout: float = 1.0) -> frozenset[str] | None:
    """Models pulled in Ollama, empty if Ollama is not running."""
    try:
        resp = httpx.get(f"{url}/api/tags", timeout=timeout)
        resp.raise_for_status()
    except httpx.HTTPError:
        return None
    return frozenset(m["name"] for m in resp.json().get("models", []))


def detect(ollama_url: str) -> Hardware:
    """Everything auto mode needs to know about this PC (under 1 s)."""
    name, vram = detect_gpu()
    return Hardware(gpu_name=name, vram_gb=vram, ollama_models=detect_ollama_models(ollama_url))
