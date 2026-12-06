"""Local LLM through Ollama's /api/chat with a JSON schema (`format`), thinking off.

    data, meta = chat_json(settings, system_prompt, user_text, schema)

Same contract as gemini.generate_json, so the extractor can swap providers. Durations come
back from Ollama in nanoseconds; we report milliseconds like everything else.
"""

import json
import time

import httpx

from backend.ai.gemini import CallMeta, ModelError
from backend.core.config import Settings


def chat_json(
    settings: Settings,
    system: str,
    user: str,
    schema: dict,
    *,
    model: str | None = None,
    timeout_s: float = 120.0,
) -> tuple[dict, CallMeta]:
    """One structured answer from the local model (cold start can take ~10 s to load it)."""
    model = model or settings.ollama_model
    body = {
        "model": model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "format": schema,
        "think": False,  # thinking adds seconds and does not help field extraction
        "stream": False,
        "keep_alive": "15m",
        "options": {"temperature": 0, "seed": 7},
    }
    t0 = time.perf_counter()
    try:
        r = httpx.post(f"{settings.ollama_url}/api/chat", json=body, timeout=timeout_s)
    except httpx.TimeoutException as e:
        raise ModelError(
            f"Ollama {model} timed out after {timeout_s:.0f} s", retryable=True, provider="ollama"
        ) from e
    except httpx.TransportError as e:
        raise ModelError(
            f"Ollama is not running at {settings.ollama_url}: start it (ollama serve)",
            retryable=False,
            provider="ollama",
        ) from e
    if r.status_code != 200:
        raise ModelError(
            f"Ollama {model} HTTP {r.status_code}: {r.text[:200]}",
            retryable=r.status_code >= 500,
            provider="ollama",
        )
    j = r.json()
    meta = CallMeta(
        "ollama",
        model,
        round((time.perf_counter() - t0) * 1000),
        j.get("prompt_eval_count"),
        j.get("eval_count"),
    )
    try:
        return json.loads(j["message"]["content"]), meta
    except (KeyError, json.JSONDecodeError) as e:
        raise ModelError(
            f"Ollama {model} returned broken JSON", retryable=True, provider="ollama"
        ) from e
