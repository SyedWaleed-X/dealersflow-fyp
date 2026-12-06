"""Gemini over plain REST (generateContent): audio transcription and JSON-schema output.

    text, meta = generate(settings, [audio_part(path), {"text": prompt}])
    data, meta = generate_json(settings, [{"text": prompt}], schema)   # dict that fits `schema`

Plain httpx instead of the google-genai SDK: two endpoints, one dependency we already have,
errors we can classify ourselves (RATIONALE C4). `ModelError.retryable` tells the workflow's
retry policy which failures are worth another try (429, 5xx, timeouts) and which are not
(bad key, bad request). The key travels in a header, never in the URL, and is never logged.

Data use (Gemini API terms): on the unpaid tier Google may use what we send to improve its
products and humans may read it. Real client voice notes need a key with billing on.
"""

import base64
import json
import time
from dataclasses import dataclass
from pathlib import Path

import httpx

from backend.core.config import Settings

BASE = "https://generativelanguage.googleapis.com/v1beta/models"
MIME = {
    ".ogg": "audio/ogg",
    ".opus": "audio/ogg",
    ".oga": "audio/ogg",
    ".webm": "audio/webm",
    ".m4a": "audio/m4a",
    ".mp4": "audio/m4a",
    ".aac": "audio/aac",
    ".mp3": "audio/mp3",
    ".wav": "audio/wav",
    ".flac": "audio/flac",
}
MAX_INLINE_BYTES = 18 * 1024 * 1024  # the whole request may be 20 MB; leave room for the prompt
RETRYABLE_STATUS = {408, 429, 500, 502, 503, 504}


class ModelError(Exception):
    """A model call failed. `retryable` says whether trying again can help."""

    def __init__(self, message: str, *, retryable: bool, provider: str):
        super().__init__(message)
        self.retryable = retryable
        self.provider = provider


@dataclass
class CallMeta:
    """What one call cost: for the run timeline and the evaluation tables."""

    provider: str
    model: str
    ms: int
    input_tokens: int | None = None
    output_tokens: int | None = None
    thinking_tokens: int | None = None


def audio_part(path: Path) -> dict:
    """An inline audio part. Voice notes are tiny (a minute of opus is ~100 KB)."""
    data = path.read_bytes()
    if len(data) > MAX_INLINE_BYTES:
        raise ModelError(
            f"{path.name} is {len(data) // 1_048_576} MB; inline audio must be under 18 MB",
            retryable=False,
            provider="gemini",
        )
    mime = MIME.get(path.suffix.lower(), "audio/wav")
    return {"inline_data": {"mime_type": mime, "data": base64.b64encode(data).decode()}}


def _post(settings: Settings, model: str, body: dict, timeout_s: float) -> tuple[dict, CallMeta]:
    if not settings.has_gemini_key:
        raise ModelError(
            "DF_GEMINI_API_KEY is empty: put it in the repo-root .env",
            retryable=False,
            provider="gemini",
        )
    key = settings.gemini_api_key.get_secret_value()  # type: ignore[union-attr]
    t0 = time.perf_counter()
    try:
        r = httpx.post(
            f"{BASE}/{model}:generateContent",
            headers={"x-goog-api-key": key},
            json=body,
            timeout=timeout_s,
        )
    except httpx.TimeoutException as e:
        raise ModelError(
            f"Gemini {model} timed out after {timeout_s:.0f} s", retryable=True, provider="gemini"
        ) from e
    except httpx.TransportError as e:
        raise ModelError(
            f"cannot reach Gemini ({type(e).__name__}); offline?", retryable=True, provider="gemini"
        ) from e
    ms = round((time.perf_counter() - t0) * 1000)
    if r.status_code != 200:
        try:
            msg = r.json()["error"]["message"]
        except (ValueError, KeyError, TypeError):
            msg = r.text[:200]
        raise ModelError(
            f"Gemini {model} HTTP {r.status_code}: {msg}",
            retryable=r.status_code in RETRYABLE_STATUS,
            provider="gemini",
        )
    j = r.json()
    usage = j.get("usageMetadata", {})
    meta = CallMeta(
        "gemini",
        j.get("modelVersion", model),
        ms,
        usage.get("promptTokenCount"),
        usage.get("candidatesTokenCount"),
        usage.get("thoughtsTokenCount"),
    )
    return j, meta


def _text(j: dict, model: str) -> str:
    try:
        parts = j["candidates"][0]["content"]["parts"]
    except (KeyError, IndexError) as e:
        reason = (j.get("candidates") or [{}])[0].get("finishReason") or j.get("promptFeedback")
        raise ModelError(
            f"Gemini {model} returned no text ({reason})", retryable=True, provider="gemini"
        ) from e
    # transcribe models may answer with an audioTranscription part instead of plain text
    out = [
        p.get("text") or (p.get("audioTranscription") or {}).get("text") or ""
        for p in parts
        if not p.get("thought")
    ]
    return "".join(out).strip()


def generate(
    settings: Settings,
    parts: list[dict],
    *,
    model: str | None = None,
    thinking: str | None = None,
    timeout_s: float = 60.0,
) -> tuple[str, CallMeta]:
    """Plain text answer. `thinking` = "minimal" | "low" | ... (Gemini 3+ thinkingLevel)."""
    model = model or settings.gemini_model
    body: dict = {"contents": [{"parts": parts}]}
    if thinking:
        body["generationConfig"] = {"thinkingConfig": {"thinkingLevel": thinking}}
    j, meta = _post(settings, model, body, timeout_s)
    return _text(j, model), meta


def generate_json(
    settings: Settings,
    parts: list[dict],
    schema: dict,
    *,
    model: str | None = None,
    thinking: str | None = "low",
    timeout_s: float = 60.0,
) -> tuple[dict, CallMeta]:
    """An answer forced into `schema` (responseJsonSchema). Still validate it with Pydantic."""
    model = model or settings.gemini_model
    config: dict = {"responseMimeType": "application/json", "responseJsonSchema": schema}
    if thinking:
        config["thinkingConfig"] = {"thinkingLevel": thinking}
    j, meta = _post(
        settings, model, {"contents": [{"parts": parts}], "generationConfig": config}, timeout_s
    )
    raw = _text(j, model)
    try:
        return json.loads(raw), meta
    except json.JSONDecodeError as e:
        raise ModelError(
            f"Gemini {model} returned broken JSON: {raw[:120]}", retryable=True, provider="gemini"
        ) from e
